import os
import glob
import config

from collect import Extractor, Cleaner, Chunker
from store import loadstore, Publication
from process import Processor, ProcessorMultiSource
from errorLog import log

def main(ePubFilename: str) -> None:
    config.app_running = True
    ePubFilename = os.path.basename(ePubFilename)
    log.setFilename(str(config.PATH_LOG / (ePubFilename + '.log')),"errors.log")
    log.printlog(f'Programm gestartet - {ePubFilename}')
    estore = loadstore(ePubFilename)
    estore.info()
    
    if not estore.source.finished or config.cfg.reload_epub:  # read epub if not already finished
        if config.cfg.reload_epub: estore.source.chunks.clear()
        eextractor = Extractor(ePubFilename)
        echunker = Chunker(config.cfg.chunker_maxp,config.cfg.chunker_maxwords)
        log.printlog(f'echunker: maxp {config.cfg.chunker_maxp} | maxwords {config.cfg.chunker_maxwords}')
        estore.chunker_maxp = config.cfg.chunker_maxp  # remember the settings the book is chunked with
        estore.chunker_maxwords = config.cfg.chunker_maxwords
        ecleaner = Cleaner(True)
        eextractor.extract_chapters()
        for extractedchapter in eextractor.chapterhtmlpkg:
            log.printlog(f'ID: {extractedchapter.chapter_id} Chapter: {extractedchapter.source_chaptername}')
            cleanedChapter = ecleaner.cleanchunks([extractedchapter])
            estore.source.chunks += echunker.chunkit(cleanedChapter)
        estore.source.set_metadata(eextractor.title,eextractor.author,eextractor.language)
        estore.source.set_finished()
        if log.errorcount > 0:
            log.error(f'{estore.pkl_filename} wurde nicht gespeichert, da es Fehler beim Einlesen des epub gab.')
        else: estore.save()

      
    chunksTotal = estore.source.number_of_chunks
    log.printlog(f'Chunks total: {str(chunksTotal)}')  
    log.saveFile()
 
    Step1TName = config.cfg.modelname + '-' + str(config.cfg.prompt1.PromptID)
    
    if config.cfg.modelname_translation != "": 
        Step2TName = config.cfg.modelname_translation + '-' + str(config.cfg.prompt2.PromptID)
    else:  
        Step2TName = config.cfg.modelname + '-' + str(config.cfg.prompt2.PromptID)
    
    if not config.cfg.publish_only:
        if config.cfg.prompt1 and config.cfg.prompt1.PromptID != 0:
            Step1T = estore.getTranslationByModelName(Step1TName)
            Step1T.set_metadata(estore.source.title,estore.source.author,estore.source.language)
            Step1T_processor = Processor(estore.source,Step1T,estore,Step1TName,config.cfg.prompt1)
            Step1T_processor.overwrite = config.cfg.force_redo
            Step1T_processor.do(config.cfg.ce_start,config.cfg.ce_stop)
        if config.cfg.prompt2 and config.cfg.prompt2.PromptID != 0:
            Step2T = estore.getTranslationByModelName(Step2TName)
            Step2T.set_metadata(estore.source.title,estore.source.author,'de-de')
            
            if config.cfg.source4prompt2 == '':  # normal translation from Step1 if no source4prompt2 set
                if config.cfg.prompt1.PromptID != 0:
                    source4step2 = estore.getTranslationByModelName(Step1TName)
                else:
                    source4step2 = estore.source
                Step2T_processor = Processor(source4step2,Step2T,estore,Step2TName,config.cfg.prompt2)
            elif ';' not in config.cfg.source4prompt2:  # use specified translation as source
                source4step2 = estore.getTranslationByModelName(config.cfg.source4prompt2)
                Step2T_processor = Processor(source4step2,Step2T,estore,Step2TName,config.cfg.prompt2)
            else:  # multi-source processing
                multiplesource4step2 = estore.getmultipleTranslationsByModelNames(config.cfg.source4prompt2)
                Step2T_processor = ProcessorMultiSource(estore.source, multiplesource4step2,Step2T,estore,Step2TName,config.cfg.prompt2)
                
            Step2T_processor.overwrite = config.cfg.force_redo
            Step2T_processor.do(config.cfg.ce_start,config.cfg.ce_stop)
              

    estore.removeEmptyTranslations()
    
    # Work and publish
    publishHTML = Publication(estore)
    publishHTML.html_filename = ePubFilename + '_SBS.html'
    publishHTML.genHTML_SideBySide([estore.source] + estore.translations,'templates/defaultsbs.css',config.cfg.ce_start,config.cfg.ce_stop)
    try:
        publishHTML.genEPUB(estore.getTranslationByModelName(Step2TName))  # publish the last translation/summary
    except Exception as e:
        log.error(f'genEPUB konnte nicht gespeichert werden: {ePubFilename}, {str(e)}')
    if config.cfg.publish_markdown:
        try:
            publishHTML.genMD(estore.getTranslationByModelName(Step2TName))
        except Exception as e:
            log.error(f'genMD konnte nicht gespeichert werden: {ePubFilename}, {str(e)}')
        try:
            publishHTML.genMD(estore.source, newfilename=f'{ePubFilename}(source).md')
        except Exception as e:
            log.error(f'genMD source konnte nicht gespeichert werden: {ePubFilename}, {str(e)}')
    
    estore.save()
    estore.info()
    log.printlog(f'{ePubFilename} - beendet.')
    log.saveFile()
    log.errorcount = 0
    config.app_running = False
    config.continue_process = True  # enable for next processing run

def run() -> None:
    if config.cfg.batch_jobs:
        for file in glob.glob(str(config.PATH_INP / "*.epub")):
            if config.continue_process: 
                main(file)
            else:
                log.printlog(f'Skipped {file} (Nutzerabbruch)')
    elif os.path.exists(config.PATH_INP / config.cfg.gePubFilename):
        main(config.cfg.gePubFilename)
    else:
        log.printlog(f'Abbruch, die Datei "{config.cfg.gePubFilename}" existiert nicht.')
    
