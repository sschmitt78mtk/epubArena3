from __future__ import annotations # pylint: disable=unused-variable
import copy
import asyncio
from typing import List, Tuple
from store import Chunk, Translation, Mainstore, no_process_chunk_types
from prompts import Promptset
from tableguard import (
    STRICT_TABLE_INSTRUCTION,
    contains_table_markup,
    count_html_rows,
    is_truncated_table,
    markdown_table_to_html,
    strip_code_fences,
)

from errorLog import log
from call import Llmcaller
import config

class Processor: 
    def __init__(self, sourcetranslation: Translation, processedTranslation: Translation, mainstore4save: Mainstore,
                 translationmodelname: str, prompt: Promptset):
        self.sourcetranslation: Translation = sourcetranslation
        self.processedTranslation = processedTranslation
        self.processedTranslation.modelname = translationmodelname
        self.processedTranslation.promptset = prompt
        self.mainstore4save = mainstore4save
        self.overwrite = False
        self.finished = False
        self.prompt = prompt
        self.aborted = False
        self.autosave = config.cfg.processor_autosave
        self.autosaveInterval = config.cfg.processor_autosave_interval

    async def _finalize_answer(self, llm, chunkitem: Chunk, nextcontent: str, max_token_budget: int = 0) -> str:
        """Normalise an answer for a table chunk so only HTML tables reach the store.

        Escalation ladder (shared by both processors): accept table markup, strip
        code fences/prose, retry exactly once with the strict instruction, convert
        a Markdown pipe table to HTML, otherwise keep the source content and record
        an error naming the chunk. An HTML table that was cut off (not closed) is
        retried once and otherwise replaced by the source content. Non-table chunks and simulation runs pass
        through untouched, and a source that is not an HTML table is never judged.
        """
        if chunkitem.chunktype != 'table':
            return nextcontent  # only table chunks are format-checked
        if not contains_table_markup(chunkitem.content):
            return nextcontent  # legacy/Markdown source: the guard cannot judge it
        if getattr(llm, 'simulate', False):
            return nextcontent  # simulation placeholder - no retry, no error
        if not nextcontent:
            return chunkitem.content

        if is_truncated_table(nextcontent):
            # cut off at the token limit: an open <table> would swallow every following chunk
            log.error(f'chunk {chunkitem.chunk_id}: Tabellen-Antwort ist abgeschnitten (Tabelle nicht '
                      f'geschlossen) - Wiederholung')
            retried = await llm.request_async(chunkitem.content, self.prompt, max_token_budget)
            if retried and contains_table_markup(retried) and not is_truncated_table(retried):
                log.warning(f'chunk {chunkitem.chunk_id}: Wiederholung lieferte eine vollstaendige HTML-Tabelle')
                self._check_row_loss(chunkitem, retried)
                return retried
            log.error(f'chunk {chunkitem.chunk_id}: Tabellen-Antwort auch bei Wiederholung unvollstaendig - '
                      f'Quellinhalt wird beibehalten')
            return chunkitem.content

        if contains_table_markup(nextcontent):
            self._check_row_loss(chunkitem, nextcontent)
            return nextcontent  # already an HTML table: stored as received

        stripped = strip_code_fences(nextcontent)
        if stripped != nextcontent and contains_table_markup(stripped) and not is_truncated_table(stripped):
            log.warning(f'chunk {chunkitem.chunk_id}: Tabellen-Antwort war in Code-Fence/Prosa '
                        f'verpackt - bereinigt uebernommen')
            self._check_row_loss(chunkitem, stripped)
            return stripped

        log.warning(f'chunk {chunkitem.chunk_id}: Tabellen-Antwort ohne Tabellen-Markup - '
                    f'Wiederholung mit strikter HTML-Anweisung')
        retry_promptset = copy.deepcopy(self.prompt)  # deepcopy: Promptset.__getstate__ returns the live __dict__
        retry_promptset.postPrompt = (self.prompt.postPrompt or '') + STRICT_TABLE_INSTRUCTION
        retried = await llm.request_async(chunkitem.content, retry_promptset, max_token_budget)
        if retried and contains_table_markup(retried) and not is_truncated_table(retried):
            log.warning(f'chunk {chunkitem.chunk_id}: Wiederholung lieferte eine HTML-Tabelle')
            self._check_row_loss(chunkitem, retried)
            return retried

        for candidate in (retried, stripped, nextcontent):
            converted = markdown_table_to_html(candidate)
            if converted:
                log.warning(f'chunk {chunkitem.chunk_id}: Markdown-Tabelle nach HTML konvertiert')
                self._check_row_loss(chunkitem, converted)
                return converted

        log.error(f'chunk {chunkitem.chunk_id}: Tabellen-Antwort konnte nicht in eine HTML-Tabelle '
                  f'umgewandelt werden - Quellinhalt wird beibehalten')
        return chunkitem.content

    def _check_row_loss(self, chunkitem: Chunk, stored_content: str) -> None:
        """Report a stored table that has fewer rows than the source table."""
        source_rows = count_html_rows(chunkitem.content)
        stored_rows = count_html_rows(stored_content)
        if source_rows > 0 and stored_rows < source_rows:
            log.error(f'chunk {chunkitem.chunk_id}: gespeicherte Tabelle hat nur {stored_rows} von '
                      f'{source_rows} Zeilen - chunk bitte erneut uebersetzen')


    async def _do_async_impl(self, start_at_chunkID=0, stop_at_chunkID=None) -> None:
        """Async implementation with parallel processing"""
        log.printlog(f'processing {self.processedTranslation.modelname}')
        if not self.prompt:
            log.error('process None-Type Prompt? - skip)')
            return
        
        # Create LLM caller
        maxNewtoken = self.prompt.maxNewToken
        if self.prompt.allowLongAnswer:
            maxNewtoken *= 3 # allow long texts for translation only
        llm = Llmcaller(config.cfg.current_open_api_modelname,
                       config.cfg.current_openai_api_base,
                       config.cfg.current_openai_api_key,
                       maxNewtoken)
        llm.temperature = self.prompt.temperature
        llm.top_p = self.prompt.top_p
        llm.system_message = self.prompt.system_message
        
        # Prepare chunks for processing
        chunks_to_process: List[Tuple[Chunk, Chunk]] = []
        existing_chunk_ids = {chunk.chunk_id for chunk in self.processedTranslation.chunks}
        skip_types = no_process_chunk_types(self.sourcetranslation)  # effective skip set for this run
        for chunkitem in self.sourcetranslation.chunks:
            if not config.continue_process:
                break
            if chunkitem.chunk_id < start_at_chunkID:
                continue
            if stop_at_chunkID and chunkitem.chunk_id > stop_at_chunkID:
                break
            
            nextprocessedchunk = self.processedTranslation.chunk_exists(chunkitem.chunk_id)
            if nextprocessedchunk and not self.overwrite:
                continue
            
            if not nextprocessedchunk:
                nextprocessedchunk = copy.deepcopy(chunkitem)
                if chunkitem.chunktype in skip_types:
                    self.processedTranslation.chunks.append(nextprocessedchunk)
            
            if chunkitem.chunktype not in skip_types:
                chunks_to_process.append((chunkitem, nextprocessedchunk))
        
        # Process chunks in parallel with semaphore limiting to concurrent calls
        semaphore = asyncio.Semaphore(config.cfg.max_concurrent_calls)
        autosaveno = 0
        
        async def process_chunk(chunkitem: Chunk, nextprocessedchunk: Chunk) -> bool:
            """Process a single chunk asynchronously"""
            async with semaphore:
                try:
                    log.printlog(f'>>> do: {chunkitem.chunk_id}/{self.sourcetranslation.number_of_chunks} '
                                f'{chunkitem.source_chaptername} ({chunkitem.chunktype})')
                    
                    if chunkitem.chunktype == 'heading' and config.cfg.translate_heading:
                        headingwordcount = chunkitem.content.count(' ') + 1  # minimum 1 Word
                        maxtokenheading = headingwordcount * 4  # translation of heading is max. 3x wordcount
                        nextcontent = await llm.request_async(
                            chunkitem.content,
                            self.prompt,
                            maxtokenheading
                        )
                    elif chunkitem.chunktype == 'heading':
                        nextcontent = chunkitem.content
                    else:
                        nextcontent = await llm.request_async(
                            chunkitem.content,
                            self.prompt
                        )
                    
                    if nextcontent:
                        nextcontent = await self._finalize_answer(llm, chunkitem, nextcontent, maxNewtoken)
                        if not self.processedTranslation.promptset.allowLongAnswer:
                            wordcountsource = chunkitem.content.count(' ')
                            wordcountnew = nextcontent.count(' ')
                            if wordcountnew > wordcountsource:
                                nextcontent = chunkitem.content + ' *99'
                        
                        nextprocessedchunk.content = nextcontent
                        if chunkitem.chunktype == 'heading' and config.cfg.translate_heading:
                            nextprocessedchunk.content = chunkitem.content + ' (' + nextcontent + ')'
                        
                        if nextprocessedchunk.chunk_id not in existing_chunk_ids:
                            self.processedTranslation.chunks.append(nextprocessedchunk)
                        log.print(f'<<< {chunkitem.chunk_id}/{self.sourcetranslation.number_of_chunks}:\n {nextprocessedchunk.content}')
                        return True
                    else:
                        log.error(f'Error LLM for chunk {chunkitem.chunk_id} - skipping')
                        return False
                        
                except Exception as e:
                    log.error(f'Error processing chunk {chunkitem.chunk_id}: {str(e)}')
                    return False
        
        # Create tasks for all chunks
        tasks = []
        for chunkitem, nextprocessedchunk in chunks_to_process:
            task = asyncio.create_task(process_chunk(chunkitem, nextprocessedchunk))
            tasks.append(task)
        
        # Process results as they complete
        for completed_task in asyncio.as_completed(tasks):
            success = await completed_task
            if success:
                autosaveno += 1
                if autosaveno >= self.autosaveInterval:
                    self.mainstore4save.save()
                    log.print('autosave estore finished.')
                    autosaveno = 0
            
            # Check if processing should be stopped
            if not config.continue_process:
                log.printlog('Processing stopped by user request')
                # Cancel remaining tasks
                for task in tasks:
                    if not task.done():
                        task.cancel()
                break
        
        # Final processing
        self.processedTranslation.chunks.sort()  # re-sort in case new translations were added
        if not self.aborted:
            self.finished = True
        
        lenprocess = len(self.processedTranslation.chunks)
        lensource = len(self.sourcetranslation.chunks)
        if lenprocess == lensource:
            self.processedTranslation.set_finished()
            log.printlog(f'processing {self.processedTranslation.modelname} {lenprocess}/{lensource} -> complete')
        else:
            log.printlog(f'processing {self.processedTranslation.modelname} {lenprocess}/{lensource}')
        
        self.mainstore4save.save()
    
    def do(self, start_at_chunkID=0, stop_at_chunkID=None) -> None:
        """Synchronous wrapper for async processing"""
        asyncio.run(self._do_async_impl(start_at_chunkID, stop_at_chunkID))
    


class ProcessorMultiSource(Processor): # pylint: disable=unused-variable
    def __init__(self, sourcetranslation: Translation, sourcetranslations: list[Translation], processedTranslation: Translation, mainstore4save: Mainstore,
                 translationmodelname: str, prompt: Promptset):
        super().__init__(sourcetranslation, processedTranslation, mainstore4save, translationmodelname, prompt)
        self.sourcetranslations: list[Translation] = sourcetranslations
        self.sourcecount = len(self.sourcetranslations)
        self.sourcemodelnames = ", ".join(t.modelname for t in self.sourcetranslations)
        log.printlog(f'Setup processorMultiSource: {", ".join(t.modelname for t in self.sourcetranslations)}')

        
    async def _do_async_impl(self, start_at_chunkID=0, stop_at_chunkID=None) -> None:
        """Async implementation for multi-source processing with parallel processing"""
        log.printlog(f'processing (multipleSources: {self.sourcecount}): {self.sourcemodelnames}')
        if not self.prompt:
            log.error('process None-Type Prompt? - skip)')
            return
        
        # Create LLM caller
        llm = Llmcaller(config.cfg.current_open_api_modelname,
                       config.cfg.current_openai_api_base,
                       config.cfg.current_openai_api_key,
                       self.prompt.maxNewToken)
        llm.temperature = self.prompt.temperature
        llm.top_p = self.prompt.top_p
        llm.system_message = self.prompt.system_message
        
        # Prepare chunks for processing
        chunks_to_process: List[Tuple[Chunk, Chunk]] = []
        existing_chunk_ids = {chunk.chunk_id for chunk in self.processedTranslation.chunks}
        skip_types = no_process_chunk_types(self.sourcetranslations[0])  # effective skip set for this run
        for chunkitem in self.sourcetranslations[0].chunks:
            if not config.continue_process:
                break
            if chunkitem.chunk_id < start_at_chunkID:
                continue
            if stop_at_chunkID and chunkitem.chunk_id > stop_at_chunkID:
                break
            
            nextprocessedchunk = self.processedTranslation.chunk_exists(chunkitem.chunk_id)
            if nextprocessedchunk and not self.overwrite:
                continue
            
            if not nextprocessedchunk:
                nextprocessedchunk = copy.deepcopy(chunkitem)
                if chunkitem.chunktype not in skip_types:
                    # defer append until processed to avoid placeholders on abort
                    pass
                else:
                    self.processedTranslation.chunks.append(nextprocessedchunk)
            
            if chunkitem.chunktype not in skip_types:
                chunks_to_process.append((chunkitem, nextprocessedchunk))
        
        # Process chunks in parallel with semaphore limiting to concurrent calls
        semaphore = asyncio.Semaphore(config.cfg.max_concurrent_calls)
        autosaveno = 0
        
        async def process_chunk(chunkitem: Chunk, nextprocessedchunk: Chunk) -> bool:
            """Process a single chunk asynchronously for multi-source"""
            async with semaphore:
                try:
                    log.printlog(f'do(multipleSources): {chunkitem.chunk_id}/{self.sourcetranslation.number_of_chunks} '
                                f'{chunkitem.source_chaptername} ({chunkitem.chunktype})')
                    
                    chunkitem0 = self._getChunkitemByChunkID(self.sourcetranslation, chunkitem.chunk_id)
                    chunkitem1 = chunkitem
                    chunkitem2 = self._getChunkitemByChunkID(self.sourcetranslations[1], chunkitem.chunk_id)
                    
                    if chunkitem0 is None:
                        log.printlog(f'chunk {chunkitem.chunk_id} in source nicht bereit')
                        return False
                    if chunkitem2 is None:
                        log.printlog(f'chunk {chunkitem.chunk_id} in {self.sourcetranslations[1].modelname} nicht bereit')
                        return False
                    
                    promptcontent = '##SOURCE:\n' + chunkitem0.content + '##SAMPLE A:\n' + chunkitem1.content + '\n##SAMPLE B:\n' + chunkitem2.content + '\n'
                    
                    nextcontent = await llm.request_async(promptcontent, self.prompt)
                    
                    if nextcontent:
                        nextcontent = await self._finalize_answer(llm, chunkitem, nextcontent, self.prompt.maxNewToken)
                        nextprocessedchunk.content = nextcontent
                        if nextprocessedchunk.chunk_id not in existing_chunk_ids:
                            self.processedTranslation.chunks.append(nextprocessedchunk)
                        log.print(f'{nextprocessedchunk.content}')
                        return True
                    else:
                        log.error(f'Error LLM for chunk {chunkitem.chunk_id} - skipping')
                        return False
                        
                except Exception as e:
                    log.error(f'Error processing chunk {chunkitem.chunk_id}: {str(e)}')
                    return False
        
        # Create tasks for all chunks
        tasks = []
        for chunkitem, nextprocessedchunk in chunks_to_process:
            task = asyncio.create_task(process_chunk(chunkitem, nextprocessedchunk))
            tasks.append(task)
        
        # Process results as they complete
        for completed_task in asyncio.as_completed(tasks):
            success = await completed_task
            if success:
                autosaveno += 1
                if autosaveno >= self.autosaveInterval:
                    self.mainstore4save.save()
                    log.print('autosave estore finished.')
                    autosaveno = 0
        
        # Final processing
        self.processedTranslation.chunks.sort()  # re-sort in case new translations were added
        if not self.aborted:
            self.finished = True
        
        lenprocess = len(self.processedTranslation.chunks)
        lensource = len(self.sourcetranslation.chunks)
        if lenprocess == lensource:
            self.processedTranslation.set_finished()
            log.printlog(f'processing {self.processedTranslation.modelname} {lenprocess}/{lensource} -> complete')
        else:
            log.printlog(f'processing {self.processedTranslation.modelname} {lenprocess}/{lensource}')
        
        self.mainstore4save.save()
    
    def do(self, start_at_chunkID=0, stop_at_chunkID=None) -> None:
        """Synchronous wrapper for async processing"""
        asyncio.run(self._do_async_impl(start_at_chunkID, stop_at_chunkID))
        
    def _getChunkitemByChunkID(self, t: Translation, chID: int) -> Chunk | None:
        chunkitem: Chunk
        for chunkitem in t.chunks:
            if chunkitem.chunk_id == chID:
                return chunkitem
        return None

