import re
import os
import ebooklib
from ebooklib import epub
from bs4 import BeautifulSoup, Tag
from markdownify import markdownify as md
from store import Chunk
from errorLog import log
import config

class Extractor: # pylint: disable=unused-variable
    def __init__(self, source_epubFilename: str):
        self.source_epubFilename = source_epubFilename
        self.epubchapters = []
        self.epubimages = []
        self.chapterhtmlpkg :list[Chunk] = []
        self.finished = False
        self.author = ''
        self.title = ''
        self.language = ''
    
    def extract_chapters(self)  -> None:
        try:
            book = epub.read_epub(str(config.PATH_INP / self.source_epubFilename))
            self.epubimages = list(book.get_items_of_type(ebooklib.ITEM_IMAGE)) + list(book.get_items_of_type(ebooklib.ITEM_COVER))
            self.epubchapters = list(book.get_items_of_type(ebooklib.ITEM_DOCUMENT))
            self.title = book.get_metadata('DC', 'title')[0][0] if book.get_metadata('DC', 'title') else 'Unbekannter Titel'
            self.author = book.get_metadata('DC', 'creator')[0][0] if book.get_metadata('DC', 'creator') else 'Unbekannter Autor'
            self.language = book.get_metadata('DC', 'language')[0][0] if book.get_metadata('DC', 'language') else 'Unbekannte Sprache'
            log.printlog(f'extract_chapters {self.title} - {self.author} - {self.language}')
        except Exception as e:
            log.error(f'{self.source_epubFilename} konnte nicht gelesen werden. {str(e)}')
            return
        bookchapter_id = 0
        for echapter in self.epubchapters:
            bookchapter_id += 1 
            source_chaptername = echapter.get_name()
            chapterhtml = self._chapter2html(echapter)
            chaptertitle = self._chapter2title(echapter)
            self.chapterhtmlpkg.append(Chunk(source_chaptername, 0, 'raw', chapterhtml))
            self.chapterhtmlpkg[-1].chapter_id = bookchapter_id
            self.chapterhtmlpkg[-1].metadata.append({'chaptertitle': chaptertitle})
        self.finished = True
    
    def _chapter2html(self, epubchapter) -> str:
        soup = BeautifulSoup(epubchapter.get_body_content(), 'html.parser')
        return str(soup)
    
    def _chapter2title(self, epubchapter) -> str:
        '''Use the first two h1 headings outside of tables as chapter title'''
        soup = BeautifulSoup(epubchapter.get_body_content(), 'html.parser')
        # headings inside a table are no structural headings and must not become the chapter title
        headings = [h1.get_text(strip=True) for h1 in soup.find_all("h1")
                    if h1.find_parent("table") is None][:2]
        headings_str = " - ".join(headings) if headings else epubchapter.get_name()
        log.printlog(f'<h1>: {headings_str}')
        return str(headings_str)

class Cleaner: # pylint: disable=unused-variable
    def __init__(self, removeEmptyLine = False, replaceNewlineChar = False,  ):
        self.removeEmptyLine = removeEmptyLine
        self.replaceNewlineChar = replaceNewlineChar
    def clean(self,html_in: str) -> str:
        html_out = html_in
        if config.cfg.use_markdown:
            html_out = md(html_out)
        if self.removeEmptyLine:
            html_out = html_out.replace('\n\n','\n')
        return html_out
    def cleanchunks(self, chunks_in: list[Chunk]) -> list[Chunk]:
        return chunks_in
    
class Chunker: # pylint: disable=unused-variable
    def __init__(self, maxps: int, maxwords: int, minwords = 50):
        self.maxps = maxps
        self.maxwords = maxwords
        self.minwords = minwords  # maxps is ignored if minwords was not reached
        self.currentChunkID = 0

    def chunkit(self, inputchunks: list[Chunk]) -> list[Chunk]:
        outputchunks : list[Chunk] = []
        if len(inputchunks) > 0:
            paracount = 0
            chunktext = ''
            sourcecode_text = ''
            heading_text = ''
            current_heading_level = None
            last_source_chaptername = inputchunks[0].source_chaptername
            last_chapter_id = inputchunks[0].chapter_id
            chunkitem: Chunk # typehint     
            for chunkitem in inputchunks:
                tag_regex = re.compile(
                    r'(?P<table><table.*?>.*?</table>)|'
                    r'(?P<pre><pre.*?>.*?</pre>)|'
                    r"(?P<img><img\s+[^>]*src=['\"]([^'\"]+)['\"][^>]*>)|"
                    r'(?P<heading><h[1-6][^>]*>.*?</h[1-6]>)|'
                    r'(?P<sourcecode><p\s+class="source-code"[^>]*>.*?</p>)|'
                    r'(?P<para><p[^>]*>.*?</p>)|'
                    r'(?P<li><li[^>]*>.*?</li>)|'
                    r'(?P<q><q[^>]*>.*?</q>)|'
                    r'(?P<dd><dd[^>]*>.*?</dd>)|'
                    r'(?P<dl><dl[^>]*>.*?</dl>)|'
                    r'(?P<dt><dt[^>]*>.*?</dt>)',
                    re.DOTALL | re.IGNORECASE
                )
                for match in tag_regex.finditer(chunkitem.content):
                    # flush accumulators when current match is of a different type
                    if not match.group('heading') and heading_text != '':
                        outputchunks.append(Chunk(last_source_chaptername, self.currentChunkID, 'heading', heading_text, last_chapter_id))
                        outputchunks[-1].headinglevel = current_heading_level
                        self.currentChunkID += 1
                        heading_text = ''
                        current_heading_level = None
                    if not match.group('sourcecode') and sourcecode_text != '':
                        outputchunks.append(Chunk(last_source_chaptername, self.currentChunkID, 'pre', sourcecode_text, last_chapter_id))
                        self.currentChunkID += 1
                        sourcecode_text = ''
                    if match.group('table'):
                        if chunktext != '':  # flush accumulated text into a chunk
                            outputchunks.append(Chunk(last_source_chaptername,self.currentChunkID,'text',chunktext,last_chapter_id))
                            self.currentChunkID +=1
                            chunktext = ''
                            paracount = 0
                        # headings inside a table are no structural headings -> render them bold
                        tablehtml = re.sub(r'<(h[1-6])[^>]*>(.*?)</\1>', r'<b>\2</b>', match.group('table'),
                                           flags=re.DOTALL | re.IGNORECASE)
                        outputchunks.append(Chunk(last_source_chaptername, self.currentChunkID, 'table', tablehtml, last_chapter_id))
                        self.currentChunkID += 1
                    elif match.group('pre'):
                        if chunktext != '':  # flush accumulated text into a chunk
                            outputchunks.append(Chunk(last_source_chaptername,self.currentChunkID,'text',chunktext,last_chapter_id))
                            self.currentChunkID +=1
                            chunktext = ''
                            paracount = 0
                        outputchunks.append(Chunk(last_source_chaptername, self.currentChunkID, 'pre', match.group('pre'), last_chapter_id))
                        self.currentChunkID += 1
                    elif match.group('img'):
                        if chunktext != '':  # flush accumulated text into a chunk
                            outputchunks.append(Chunk(last_source_chaptername,self.currentChunkID,'text',chunktext,last_chapter_id))
                            self.currentChunkID +=1
                            chunktext = ''
                            paracount = 0
                        src_match = re.search(r'''src=['"]([^'"]+)['"]''', match.group('img'))
                        if src_match:
                            src = src_match.group(1)
                            imagefilename = 'images/' + os.path.basename(str(src))  # standardize path
                            outputchunks.append(Chunk(last_source_chaptername, self.currentChunkID, 'image', imagefilename, last_chapter_id))
                            self.currentChunkID += 1
                    elif match.group('heading'):
                        if chunktext != '':  # flush accumulated text into a chunk
                            outputchunks.append(Chunk(last_source_chaptername,self.currentChunkID,'text',chunktext,last_chapter_id))
                            self.currentChunkID +=1
                            chunktext = ''
                            paracount = 0
                        # Extract heading level (e.g., 'h2') from the tag
                        heading_html = match.group('heading')
                        heading_level_match = re.match(r'<(h[1-6])', heading_html, re.IGNORECASE)
                        heading_level = heading_level_match.group(1) if heading_level_match else None
                        text = re.sub(r'<.*?>', '', heading_html).strip()
                        # collect consecutive headings of the same level
                        if current_heading_level is not None and heading_level != current_heading_level:
                            # heading level changed -> flush accumulated headings
                            outputchunks.append(Chunk(last_source_chaptername, self.currentChunkID, 'heading', heading_text, last_chapter_id))
                            outputchunks[-1].headinglevel = current_heading_level
                            self.currentChunkID += 1
                            heading_text = ''
                        if heading_text != '':
                            heading_text += '\n'
                        heading_text += text
                        current_heading_level = heading_level
                    elif match.group('sourcecode'):
                        if chunktext != '':  # flush accumulated text into a chunk
                            outputchunks.append(Chunk(last_source_chaptername,self.currentChunkID,'text',chunktext,last_chapter_id))
                            self.currentChunkID +=1
                            chunktext = ''
                            paracount = 0
                        # collect consecutive source-code paragraphs
                        if sourcecode_text != '':
                            sourcecode_text += '\n'
                        sourcecode_text += match.group('sourcecode')
                    elif match.group('para'):
                        if chunktext != '': chunktext += '\n'
                        paracount +=1
                        text = re.sub(r'<.*?>', '', match.group('para')).strip()
                        if (chunktext.count(' ') + text.count(' ')) > self.maxwords or paracount >= self.maxps:
                            if chunktext != '':
                                outputchunks.append(Chunk(last_source_chaptername, self.currentChunkID, 'text', chunktext, last_chapter_id))
                                self.currentChunkID += 1
                            chunktext = '\n' + text
                            paracount = 1
                        else:
                            chunktext += '\n' + text
                    elif match.group('li'):
                        text = re.sub(r'<.*?>', '', match.group('li')).strip()
                        chunktext += '\n* ' + text
                        paracount +=1
                    elif match.group('q'):
                        text = re.sub(r'<.*?>', '', match.group('q')).strip()
                        chunktext += '\n' + text
                        paracount +=1
                    elif match.group('dd'):
                        text = re.sub(r'<.*?>', '', match.group('dd')).strip()
                        chunktext += '\n' + text
                        paracount +=1
                    elif match.group('dl'):
                        text = re.sub(r'<.*?>', '', match.group('dl')).strip()
                        chunktext += '\n' + text
                        paracount +=1
                    elif match.group('dt'):
                        text = re.sub(r'<.*?>', '', match.group('dt')).strip()
                        chunktext += '\n' + text
                        paracount +=1                        
                        
                # flush remaining source-code blocks and headings
                if sourcecode_text != '':
                    outputchunks.append(Chunk(last_source_chaptername, self.currentChunkID, 'pre', sourcecode_text, last_chapter_id))
                    self.currentChunkID += 1
                    sourcecode_text = ''
                if heading_text != '':
                    outputchunks.append(Chunk(last_source_chaptername, self.currentChunkID, 'heading', heading_text, last_chapter_id))
                    outputchunks[-1].headinglevel = current_heading_level
                    self.currentChunkID += 1
                    heading_text = ''
                    current_heading_level = None
                last_source_chaptername = chunkitem.source_chaptername
                last_chapter_id = chunkitem.chapter_id    
            if chunktext != '':  # capture last paragraph in chapter
                outputchunks.append(Chunk(chunkitem.source_chaptername,self.currentChunkID,'text',chunktext,chunkitem.chapter_id)) 
                self.currentChunkID +=1
                paracount = 0
                chunktext = ''       
        for chunkitem in outputchunks:
            log.printlog(f'id: {chunkitem.chapter_id}, {chunkitem.source_chaptername}, {chunkitem.chunk_id}, {chunkitem.chunktype}, (wordcount: {chunkitem.content.count(" ")})')
        return outputchunks
    
def splitpara(fullchunktext: str, maxwords: int) -> list[str]:
    """
    Split a paragraph into chunks whose word count just exceeds maxwords.

    Args:
        fullchunktext: The complete paragraph as a string
        maxwords: Maximum word count per chunk

    Returns:
        List of chunks, each containing several sentences
    """
    # detect sentences with regex
    sentences = re.split(r'(?<!\w\.\w.)(?<![A-Z][a-z]\.)(?<=\.|\?|\!)\s', fullchunktext)
    
    chunks = []
    current_chunk = ""
    current_wordcount = 0
    
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
            
        sentence_wordcount = sentence.count(' ') + 1  # count words (spaces + 1)
        
        # if the sentence alone would exceed the limit, add it separately
        if sentence_wordcount > maxwords:
            # store previous chunk if present
            if current_chunk:
                chunks.append(current_chunk)
                current_chunk = ""
                current_wordcount = 0
            
            chunks.append(sentence)
            continue
        
        # check if the sentence fits into the current chunk
        if current_wordcount + sentence_wordcount <= maxwords:
            if current_chunk:
                current_chunk += " " + sentence
            else:
                current_chunk = sentence
            current_wordcount += sentence_wordcount
        else:
            # maxwords would be exceeded - store current chunk
            if current_chunk:
                chunks.append(current_chunk)
            
            # start new chunk with current sentence
            current_chunk = sentence
            current_wordcount = sentence_wordcount
    
    # store remaining chunk if present
    if current_chunk:
        chunks.append(current_chunk)
    
    return chunks