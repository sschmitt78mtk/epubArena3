from __future__ import annotations # pylint: disable=unused-variable
from typing import Any
import pickle
import os
from pathlib import Path
import html
import base64  # for embedding images
import ebooklib
from ebooklib import epub
from errorLog import log
import config
from prompts import Promptset
import markdown

    
class Chunk:
    def __init__(self, source_chaptername: str, chunk_id: int, chunktype: str, content: str, chapter_id = None):
        self.source_chaptername = source_chaptername
        self.chapter_id = chapter_id
        self.chunk_id = chunk_id
        self.content = content
        self.chunktype = chunktype  # text, image, heading, table, raw
        self.headinglevel = ''
        self.imagedata = ''
        self.metadata: list[dict[str, Any]] = []
    
    def htmlp(self) -> str:  # for epub publication
        if self.chunktype == 'table' or self.chunktype == 'pre':
            return self.content
        htmlsafecontent = htmlsafe(self.content)
        htmlp = ''
        if self.chunktype == "heading":
            htmlp = f'<{self.headinglevel}>{htmlsafecontent}</{self.headinglevel}>'
        elif self.chunktype == "image":
            htmlp = f'<figure class="mediaobject"><img src="{htmlsafecontent.replace("../","")}" /></figure>'
        elif self.chunktype == "table":
            htmlp = f'<div class ="etable">{htmlsafecontent}</div>'
        else:
            content2 = htmlsafecontent
            if config.cfg.use_markdown: content2 = markdown.markdown(content2)
            if '\n' in content2:
                content2 = content2.replace('\n', '<br>').replace('</p><br>','</p>')
            htmlp = f'<p class="normal">{content2}</p>\n'
        return htmlp
    
    def __lt__(self, other):
         return self.chunk_id < other.chunk_id

class Translation:
    def __init__(self, modelname: str):
        self.modelname = modelname
        self.promptset = Promptset(0,'','','','New')
        self.chunks : list[Chunk] = [] 
        self.number_of_chunks = 99999
        self.finished = False
        self.chunk_type_no_process = ['image','pre']
        self.author = ''
        self.title = ''
        self.language = ''
    
    def chunk_exists(self, chunk_id: int) -> Chunk | None:
        chunk_asked_for: Chunk # typehint
        for chunk_asked_for in self.chunks:
            if chunk_asked_for.chunk_id == chunk_id: return chunk_asked_for
        return None
    
    def set_metadata(self, booktitle: str, bookauthor: str, booklanguage: str) -> None:
        self.title = booktitle
        self.author = bookauthor
        self.language = booklanguage
    
    def set_finished(self, finishstate = True) -> None:
        if finishstate:
            self.number_of_chunks = len(self.chunks)
            self.finished = True
        else:
            self.number_of_chunks = 9999
            self.finished = False
            
    def info(self) -> str:
        modelinfo = f'Modellname: {self.modelname}\n'
        promptinfo = f'{self.promptset.info()}\n'
        wordcountt = 0
        for chunkitem in self.chunks:
            wordcountt += chunkitem.content.count(' ')
        wordcount = f'wordcount: {str(wordcountt)}\n'
        return modelinfo + promptinfo + wordcount

                  

NO_PROCESS_CHUNK_TYPES = ['image', 'pre']  # chunk types that are never sent to the language model


def no_process_chunk_types(translation_obj=None) -> list[str]:  # pylint: disable=unused-variable
    '''Effective skip set: base types of the translation, plus table unless it is enabled.'''
    skip_types = list(getattr(translation_obj, 'chunk_type_no_process', None) or NO_PROCESS_CHUNK_TYPES)
    if not getattr(config.cfg, 'translate_tables', False) and 'table' not in skip_types:
        skip_types.append('table')
    return skip_types


class Mainstore:
    def __init__(self, source_epub_filename: str):
        self.source_epub_filename = source_epub_filename
        self.pkl_filename = source_epub_filename + '.pkl'
        self.source : Translation = Translation('Original')
        self.translations : list[Translation] = []
        self.finished = False
        self.chunker_maxp: int | None = None  # chunker settings the source was chunked with
        self.chunker_maxwords: int | None = None
   
    def chunker_info(self) -> str:
        '''Chunker settings of the book, or "unknown" for stores saved before they were recorded.'''
        maxp = getattr(self, 'chunker_maxp', None)
        maxwords = getattr(self, 'chunker_maxwords', None)
        if maxp is None or maxwords is None:
            return 'chunker: unknown'
        return f'chunker: maxp {maxp} | maxwords {maxwords}'

    def save(self) -> None:
        try:
            with open(config.PATH_PKL / self.pkl_filename, 'wb') as file:
                pickle.dump(self, file)
        except Exception as exc:
            log.error(f'Fehler beim Schreiben von {self.pkl_filename}, {str(exc)}')
            
    def getTranslationByModelName(self, modelname: str) -> Translation:
        '''
        Create a translation if none exists with the given model name.
        '''
        for t in self.translations:
            if t.modelname == modelname: 
                log.printlog(f'translation mit modelname {modelname} gefunden')
                return t
        newTranslation = Translation(modelname)
        newTranslation.number_of_chunks = self.source.number_of_chunks
        self.translations.append(newTranslation)
        log.printlog(f'translation mit modelname {modelname} nicht gefunden, wird erstellt')
        return newTranslation
    
    def getmultipleTranslationsByModelNames(self, modelnames: str) -> list[Translation]:
        '''
        Return a list of translations for multiple model names separated by semicolons.
        '''
        translationNames = [item.strip() for item in modelnames.split(';')]
        translations: list[Translation] = []
        for translationName in translationNames:        
            notfound = True
            for t in self.translations:
                if t.modelname == translationName: 
                    log.printlog(f'translation mit modelname {translationName} gefunden')
                    translations.append(t)
                    notfound = False                 
            if notfound:
                newTranslation = Translation(translationName)
                newTranslation.number_of_chunks = self.source.number_of_chunks
                self.translations.append(newTranslation)
                translations.append(newTranslation)
                log.printlog(f'translation mit modelname {translationName} nicht gefunden, wird erstellt')
        return translations
        
    def info(self) -> None:
        log.printlog(f'estore translations: {str(len(self.translations))}')
        for tr in self.translations:
            log.printlog(f'estore translation modelname : {str(tr.modelname)} - {tr.language} - ({str(len(tr.chunks))} chunks)')
    
    def removeEmptyTranslations(self) -> None:
        # Der Pythonic-Weg, um Elemente basierend auf einer Bedingung zu entfernen, ist die Verwendung einer 
        # List Comprehension. Dabei erstellst du eine neue Liste, die nur die Elemente enthält, die die 
        # Bedingung erfüllen.
        self.translations = [t for t in self.translations if len(t.chunks) != 0]    
    
    def removeTranslationsByName(self, modname: str) -> None:
        log.printlog(f'Translation mit Name "{modname}" aus store gelöscht (falls vorhanden).')
        self.translations = [t for t in self.translations if t.modelname != modname]                                       
   
def apply_chunker_params(estore: Mainstore) -> None: # pylint: disable=unused-variable
    '''Write the chunker settings stored with a book into the active configuration (if present).'''
    maxp = getattr(estore, 'chunker_maxp', None)
    maxwords = getattr(estore, 'chunker_maxwords', None)
    if maxp is None or maxwords is None:
        return
    config.cfg.chunker_maxp = maxp
    config.cfg.chunker_maxwords = maxwords
    log.printlog(f'Chunker-Einstellungen aus Store übernommen: maxp {maxp} | maxwords {maxwords}')

def loadstore(source_epub_filename: str) -> Mainstore: # pylint: disable=unused-variable
    pkl_filename = config.PATH_PKL / (source_epub_filename + '.pkl')
    try:
        with open(pkl_filename, 'rb') as file:
            data = pickle.load(file)
        log.printlog(f'Daten aus PKL-Datei {pkl_filename} geladen.')
        return data
    except Exception as exc:
            log.printlog(f'{pkl_filename} konnte nicht geladen werden. {str(exc)}')
            return (Mainstore(source_epub_filename)) # wenn es nicht geladen werden kann, einen neuen erstellen  
      
      
class Publication: # pylint: disable=unused-variable
    def __init__(self, mainstoreproject: Mainstore):
        self.mainstoreproject = mainstoreproject
        self.source_epub_filename = mainstoreproject.source_epub_filename
        self.html_filename = self.source_epub_filename + '.html'
        self.outputpath = ''
    
    def genHTML(self, translation_project: Translation, css_file = 'templates/default.css', 
                link_to_pictures = False, save_file = True) -> str:
        css = self._loadcss(css_file)
        html_str =  f'<html><head><style>{css}</style>'
        html_str += '<meta http-equiv="content-type" content="text/html; charset=UTF-8">'
        if not translation_project.finished:
            html_str += '<meta http-equiv="refresh" content="30" >'
        html_str += f'<title>{self.source_epub_filename} - summary</title></head>\n<body>\n'
        for chunk_item in translation_project.chunks:
            log.print(f'genHTML: {chunk_item.chunk_id}/{translation_project.number_of_chunks} {chunk_item.source_chaptername}')
            html_str += self._chunk_to_html(chunk_item, link_to_pictures)
        html_str += translation_project.promptset.info()
        html_str += '</body>\n</html>'
        if save_file:
            try:
                with open(config.PATH_OUT / self.html_filename, "w", encoding="utf-8") as text_file:
                    text_file.write(html_str)
            except Exception as exc:
                log.error(f'Fehler beim Schreiben von {self.html_filename}, {str(exc)}')
        return html_str

    def _chunk_to_html(self, chunk_item: Chunk, link_to_pictures: bool) -> str:
        '''Render a single chunk for the plain HTML publication.'''
        if chunk_item.chunktype == 'image':
            if link_to_pictures:  # for epub publishing
                return f'<figure class="mediaobject"><img src="{chunk_item.content.replace("../","")}" /></figure>'
            mime, base64_string = getbase64image(self.source_epub_filename, chunk_item.content)
            return f'<img class= "figure" src="data:image/{mime};base64,{base64_string}" />\n'
        if chunk_item.chunktype == 'heading':
            return f'<{chunk_item.headinglevel}>{chunk_item.content}</{chunk_item.headinglevel}>'
        if chunk_item.chunktype == 'table':
            return f'<div class ="etable">{chunk_item.content}</div>'
        if chunk_item.chunktype == 'pre':  # code is published raw, never escaped into a paragraph
            return chunk_item.content
        return f'<p>{chunk_item.content}<br><cs class="chunkid">{chunk_item.chunk_id}</cs></p>'

    def genHTML_SideBySide(self, translation_projects: list[Translation], css_file = 'templates/defaultsbs.css',
                           start_at_chunk_id = 0, stop_at_chunk_id = None, nav_style = 1) -> None:
        css = self._loadcss(css_file)
        numcolumns = len(translation_projects)
        html_str =  f'<html><head><style>{css}</style>'
        if nav_style == 1:
            js = self._loadcss('templates/defaultsbs.js')
            html_str +=  f'<script>{js}'
            for i, k in enumerate(translation_projects):
                html_str += f"\nconst toggleCol{str(i+1)} = document.getElementById('toggleCol{str(i+1)}');"
                html_str += f"\ntoggleCol{str(i+1)}.addEventListener('change', function() " + '{toggleColumn(' + str(i) + ', this.checked);});'
            html_str += "const textcompare = document.getElementById('textcompare');"
            html_str += "\ntextcompare.addEventListener('change', function() {toggleColumn(99, this.checked);});"
            html_str += "\n});\n</script>\n"
        html_str += '<meta http-equiv="content-type" content="text/html; charset=UTF-8">'
        html_str += f'<title>{self.source_epub_filename} - summary</title></head>\n<body>\n'
        if nav_style == 1:
            html_str += '<nav class="navbar"><div class="controls">'
            for i, transl_project in enumerate(translation_projects): #  in range(len(translation_projects)):
                html_str += f'<label><input type="checkbox" id="toggleCol{str(i+1)}" checked>{transl_project.modelname} ({str(i+1)})</label>'    
            html_str += '<label><input type="checkbox" id="textcompare">compare</label></div></nav>'
        html_str += '<div class="content">'
        html_str += '<table id="translationstable" width="100%" cellspacing="2" cellpadding="2" border="1">'
        html_str += '<thead class="printhead"><tr>'
        for i, transl_project in enumerate(translation_projects):
            html_str += f'<td class="translation">{htmlsafe(transl_project.modelname)} ({str(i+1)})</td>'
        html_str += '</tr></thead>'
        html_str += '<tbody>\n' 
        log.print(f'genHTMLsbs: {translation_projects[0].number_of_chunks} chunks...')
        for chunk_item in translation_projects[0].chunks:
            if chunk_item.chunk_id < start_at_chunk_id: continue
            if stop_at_chunk_id and chunk_item.chunk_id > stop_at_chunk_id: break
            htmlsafecontent = htmlsafe(chunk_item.content) 
            if chunk_item.chunktype == 'image':
                mime, base64_string = getbase64image(self.source_epub_filename,chunk_item.content)
                html_str += f'<tr class="imagerow"><th colspan="{numcolumns}"><img src="data:image/{mime};base64,{base64_string}" /></th></tr>\n'
            elif chunk_item.chunktype == 'heading':
                html_str += f'<tr class="headingrow"><th colspan="{numcolumns}"><{chunk_item.headinglevel}>{htmlsafecontent}</{chunk_item.headinglevel}></th></tr>\n'
                html_str += '<tr class="headingrow-print">'
                for tproject in translation_projects:
                    printheading = htmlsafe(self._content_by_chunk_id(chunk_item.chunk_id, tproject))
                    printheading = self._heading_for_print(printheading, htmlsafecontent)
                    html_str += f'<td class="translation"><{chunk_item.headinglevel}>{printheading}</{chunk_item.headinglevel}></td>'
                html_str += '</tr>\n'

            elif chunk_item.chunktype in {'table', 'pre'}:
                # table and code rows: one cell per column, translation falls back to the source
                html_str += f'<tr class="{chunk_item.chunktype}"><td class="translation">{chunk_item.content}<br><cs class="chunkid">{chunk_item.chunk_id}</cs></td>'
                for tproject in translation_projects[1:]:  # skip first (source)
                    content2 = self._content_by_chunk_id(chunk_item.chunk_id,tproject)
                    if not content2 or content2 == '-': content2 = chunk_item.content  # no translation -> original
                    html_str += f'<td class="translation"><div>{content2}</div></td>'
                html_str += '</tr>\n'
            else:
                # column 1 source, column 2 translation
                content_source = htmlsafecontent
                if config.cfg.use_markdown: content_source = markdown.markdown(content_source)
                html_str += f'<tr><td class="translation">{content_source}<br><cs class="chunkid">{chunk_item.chunk_id}</cs></td>'
                for tproject in translation_projects[1:]:  # skip first (source)
                    content2 = htmlsafe(self._content_by_chunk_id(chunk_item.chunk_id,tproject))
                    if config.cfg.use_markdown: content2 = markdown.markdown(content2)
                    # print(content2)
                    html_str += f'<td class="translation"><div>{content2}</div></td>'
                html_str += '</tr>\n'  
    
        html_str += '<tr class="inforow">'
        html_str += ('<td class="translation">' + translation_projects[0].info().replace("\n","<br>")
                     + htmlsafe(self.mainstoreproject.chunker_info()) + '</td>')
        for tproject in translation_projects[1:]:  # skip first (source)
            html_str += '<td class="translation">' + tproject.info().replace("\n","<br>")+ '</td>'
        html_str += '</tr>\n'  
        html_str += '</tbody></table><br></div>\n</body>\n</html>'
        try:
            with open(config.PATH_OUT / self.html_filename, "w", encoding="utf-8") as text_file:
                    text_file.write(html_str)
            log.print(f'genHTMLsbs ({self.html_filename}): {translation_projects[0].number_of_chunks} chunks finished.')
        except Exception as exc:
            log.error(f'Fehler beim Schreiben von {self.html_filename}, {str(exc)}')
    
    def _heading_for_print(self, heading_text: str, source_heading: str) -> str:
        '''Reduce a stored bilingual heading of the shape `<source> (<translation>)` to its translation part.

        Display only: the stored text and the merged on-screen heading row stay untouched.
        '''
        prefix = f'{source_heading} ('
        if source_heading and heading_text.startswith(prefix):
            reduced = heading_text[len(prefix):]
            if reduced.endswith(')'):
                reduced = reduced[:-1]
            return reduced
        return heading_text

    def _content_by_chunk_id(self, chunk_id: int, translation_obj: Translation) -> str:
        for chunk_item in translation_obj.chunks:
            if chunk_item.chunk_id == chunk_id: return chunk_item.content
        return '-'
    
                       
    def _loadcss(self, css_file) -> str:
        try:
            css = Path(css_file).read_text(encoding="UTF-8")
        except Exception as e:
            print(f'{css_file} nicht vorhanden. {str(e)}')
            css = ''
        return css
    
    def genMD(self, translation_obj: Translation, newfilename = None) -> None:
        if len(translation_obj.chunks) == 0:
            log.error(f'genMD Fehler - Translation {translation_obj.modelname} hat keine chunks.')
            return
        
        mdfilename = f'{self.source_epub_filename}_{translation_obj.modelname}.md'
        if newfilename: mdfilename = newfilename
        log.printlog(f'Erzeuge Markdown {mdfilename}')
        
        md_str = f'# {translation_obj.title}\n\n'
        md_str += f'*{translation_obj.author} ({translation_obj.modelname})*\n\n'
        
        chunk_item: Chunk
        for chunk_item in translation_obj.chunks:
            if chunk_item.chunktype == 'image':
                imagepath = chunk_item.content.replace('../', '')
                md_str += f'![image]({imagepath})\n\n'
            elif chunk_item.chunktype == 'heading':
                level = int(chunk_item.headinglevel[1]) if chunk_item.headinglevel and len(chunk_item.headinglevel) > 1 else 1
                md_str += f'{"#" * level} {chunk_item.content}\n\n'
            elif chunk_item.chunktype == 'table' or chunk_item.chunktype == 'pre':
                md_str += f'{chunk_item.content}\n\n'
            else:
                md_str += f'{chunk_item.content}\n\n'
        
        try:
            with open(config.PATH_OUT / mdfilename, 'w', encoding='utf-8') as text_file:
                text_file.write(md_str)
            log.printlog(f'Markdown gespeichert: {mdfilename}')
        except Exception as exc:
            log.error(f'Fehler beim Schreiben von {mdfilename}, {str(exc)}')
    
    def genEPUB(self, translation_obj: Translation, newfilename = None) -> None:
        if len(translation_obj.chunks) > 0:
            epubfilename = f'{self.source_epub_filename}_{translation_obj.modelname}.epub'
            if newfilename: epubfilename = newfilename
            log.printlog(f'Erzeuge ePub {epubfilename}')
            book = epub.EpubBook()
            book.set_identifier("123456")
            book.set_title(translation_obj.title)
            book.set_language(translation_obj.language)
            book.add_author(f'{translation_obj.author} ({translation_obj.modelname})')
            all_chapters = []
            chapter_name_last_used = translation_obj.chunks[0].source_chaptername
            chapter_title = self.source_epub_filename  # workaround: chunk 0 has no title
            all_chapters.append(epub.EpubHtml(title=chapter_title, file_name=f'ID{translation_obj.chunks[0].chunk_id}.xhtml', lang="de"))
            chapter_text = ''
            chunk_item: Chunk
            for chunk_item in translation_obj.chunks:
                if chapter_name_last_used != chunk_item.source_chaptername:  # new chapter -> start new chapter
                    chapter_name_last_used = chunk_item.source_chaptername
                    chapter_title = None  # chunk_item.metadata[0]['chaptertitle']
                    if not chapter_title: chapter_title = f'{chapter_name_last_used} - ID{translation_obj.chunks[0].chunk_id}'
                    all_chapters.append(epub.EpubHtml(title=f'{chapter_name_last_used} - ID{chunk_item.chunk_id}', file_name=f'ID{chunk_item.chunk_id}.xhtml', lang="de"))
                if all_chapters[-1].content:
                    chapter_text = str(all_chapters[-1].content)
                else: 
                    chapter_text = ''
                chapter_text += chunk_item.htmlp()
                all_chapters[-1].content = chapter_text
            
            for echapter in all_chapters:
                book.add_item(echapter)        
    
            booksource = epub.read_epub(str(config.PATH_INP / self.source_epub_filename))
            epubimages = list(booksource.get_items_of_type(ebooklib.ITEM_IMAGE)) + list(booksource.get_items_of_type(ebooklib.ITEM_COVER))
            for image in epubimages:
                image.file_name = 'images/' + os.path.basename(image.file_name)  # standardize path
                book.add_item(image)
            
            book.toc = all_chapters  # table of contents
            book.spine = ["nav"] + all_chapters  # spine (reading order)
            book.add_item(epub.EpubNcx())  # add standard navigation file
            book.add_item(epub.EpubNav())

            try:
                epub.write_epub(str(config.PATH_OUT / epubfilename), book, {})
            except Exception as exc:
                log.error(f'Fehler beim Schreiben von {epubfilename}, {str(exc)}')
        else:
            log.error(f'genEPUB Fehler - Translation {translation_obj.modelname} hat keine chunks. ')
        log.saveFile()
        
    
def getbase64image(epubfilename, imagefilename) -> tuple[str | None, str | None]:
    imagefilename = imagefilename.replace('../','')
    try:
        book = epub.read_epub(str(config.PATH_INP / epubfilename))
        epubimages = list(book.get_items_of_type(ebooklib.ITEM_IMAGE)) + list(book.get_items_of_type(ebooklib.ITEM_COVER))
        for image in epubimages:
            if image.get_name() == imagefilename:
                image_data = image.content  # Binärdaten des Bildes
                image64data = base64.b64encode(image_data).decode("utf-8")  # convert to base64
                ext = image.file_name.split(".")[-1]
                mime_type = f"image/{'jpeg' if ext == 'jpg' else ext}"  # "jpg" → "jpeg" for HTML
                return mime_type, image64data
        # not found? try searching without path
        imagefilename_wo_path = os.path.basename(imagefilename)
        for image in epubimages:
            if os.path.basename(image.file_name) == imagefilename_wo_path:
                image_data = image.content  # Binärdaten des Bildes
                image64data = base64.b64encode(image_data).decode("utf-8")  # Base64 umwandeln
                ext = image.file_name.split(".")[-1]
                mime_type = f"image/{'jpeg' if ext == 'jpg' else ext}"  # "jpg" → "jpeg" für HTML
                return mime_type, image64data
    except Exception as exc:
        log.error (f'Grafikdatei: {imagefilename} nicht in epub: {epubfilename} oder ePub konnte nicht gelesen werden, {str(exc)}')    
    log.error (f'Grafikdatei: {imagefilename} nicht in epub: {epubfilename}')
    return None, None

def htmlsafe(inputstr: str) -> str:
    outputstr = inputstr.replace("```", "'''")
    outputstr = outputstr.replace(' ',' ')  # replace non-breaking spaces
    outputstr = html.escape(outputstr)
    return outputstr