"""An owner-authorized, read-only fetch of one public HTTPS text page."""
from dataclasses import dataclass
from hashlib import sha256
from html.parser import HTMLParser
from http.client import HTTPSConnection
import ipaddress
import re
import socket
import ssl
from time import monotonic
from urllib.parse import unquote, urlsplit

MAX_BYTES=512*1024
HOST=re.compile(r'(?i)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}\Z')
REQUEST=re.compile(r'(?is)(?:please )?(?:read|check) (?:the )?public (?:web )?page "([^"\s]{5,1070})"'
                   r'(?:[,:] +| and )(.{2,1200})')
COMPARE=re.compile(r'(?is)(?:please )?compare (?:the )?public (?:web )?pages '
                   r'"([^"\s]{5,1070})" and "([^"\s]{5,1070})"(?:[,:] +| and )(.{2,1200})')
WORDS=re.compile(r'[A-Za-z0-9]{3,}')
NOISE={'and','the','how','what','which','about','does','with','your','from','tell','says','this','page'}


@dataclass(frozen=True)
class PublicPage:
    url: str
    sha256: str
    title: str
    passages: tuple[str,...]


def address_for(url):
    if (not isinstance(url,str) or len(url)>1100 or '\\' in url or
            not url.isascii() or any(ord(char)<=32 or ord(char)==127 for char in url)):
        raise ValueError('Name one plain public HTTPS page')
    path=urlsplit(url)
    host=path.hostname
    if (path.scheme!='https' or not host or not HOST.fullmatch(host) or
            path.netloc.casefold()!=host.casefold() or path.query or path.fragment or '?' in url or '#' in url):
        raise ValueError('Use a public HTTPS hostname without credentials, ports, query or fragment')
    if host.casefold().endswith(('.localhost','.local','.internal','.test','.invalid','.home.arpa')):
        raise ValueError('Local and private hosts are not used for web reading')
    raw=path.path or '/'
    decoded=unquote(raw,errors='strict')
    if '\\' in decoded or any(ord(char)<32 or ord(char)==127 for char in decoded) or not raw.startswith('/'):
        raise ValueError('The public page path is not valid')
    return host.casefold(),raw


def public_addresses(host,resolver=socket.getaddrinfo):
    entries=resolver(host,443,type=socket.SOCK_STREAM)
    addresses=[]
    for item in entries:
        candidate=ipaddress.ip_address(item[4][0])
        if (not candidate.is_global or candidate.is_multicast or candidate.is_reserved or
                getattr(candidate,'ipv4_mapped',None) is not None):
            raise ValueError('Host resolution included a non-public destination; no connection was made')
        if candidate not in addresses:
            addresses.append(candidate)
    if not addresses:
        raise ValueError('The public host could not be resolved')
    return tuple(addresses)


class PinnedHTTPS(HTTPSConnection):
    """Resolve once, then pin the TLS connection to that public destination."""
    def __init__(self,host,address):
        super().__init__(host,443,timeout=8,context=ssl.create_default_context())
        self._validated_address=address

    def connect(self):
        addr=self._validated_address
        version=socket.AF_INET6 if addr.version==6 else socket.AF_INET
        raw=socket.socket(version,socket.SOCK_STREAM)
        raw.settimeout(self.timeout)
        try:
            raw.connect((str(addr),443,0,0) if addr.version==6 else (str(addr),443))
            self.sock=self._context.wrap_socket(raw,server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


class PageText(HTMLParser):
    hidden={'script','style','nav','header','footer','noscript','svg','template','form','iframe','object'}
    structure={'p','li','h1','h2','h3','h4','h5','article','section','blockquote','br','pre'}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skipped=[]
        self.title=[]
        self.in_title=False
        self.visible=[]
    def handle_starttag(self,tag,attrs):
        if tag in self.hidden:
            self.skipped.append(tag)
        elif not self.skipped:
            if tag=='title':
                self.in_title=True
            elif tag in self.structure:
                self.visible.append('\n')
    def handle_endtag(self,tag):
        if self.skipped:
            if tag==self.skipped[-1]:
                self.skipped.pop()
        elif tag=='title':
            self.in_title=False
        elif tag in self.structure:
            self.visible.append('\n')
    def handle_data(self,data):
        if not self.skipped:
            (self.title if self.in_title else self.visible).append(data)


def extract(payload,content_type,url):
    mime,_,parameters=content_type.partition(';')
    mime=mime.strip().casefold()
    charset=re.search(r'(?i)\bcharset\s*=\s*["\']?([a-z0-9_-]+)',parameters)
    if charset and charset[1].casefold() not in ('utf-8','utf8','us-ascii'):
        raise ValueError('This public page does not use supported UTF-8 or ASCII text')
    document=payload.decode('utf-8-sig','strict')
    if mime=='text/html':
        parser=PageText()
        parser.feed(document)
        parser.close()
        title=' '.join(''.join(parser.title).split())[:180]
        document=''.join(parser.visible)
    elif mime=='text/plain':
        title=''
    else:
        raise ValueError('The page is not an HTML or plain-text document')
    passages=[]
    for block in document.splitlines():
        clean=' '.join(block.split())
        for offset in range(0,len(clean),900):
            passages.append(clean[offset:offset+900])
    if not passages:
        raise ValueError('No readable public text was returned')
    return PublicPage(url,sha256(payload).hexdigest(),title or 'Public page',tuple(passages))


def fetch_public_page(url,*,resolver=socket.getaddrinfo,connect=PinnedHTTPS):
    host,path=address_for(url)
    address=next((value for value in public_addresses(host,resolver) if value.version==4),None)
    if address is None:
        raise ValueError('This web reader needs a public IPv4 destination')
    conn=connect(host,address)
    try:
        conn.request('GET',path,headers={'Accept':'text/html, text/plain','Accept-Encoding':'identity',
                                        'User-Agent':'Cobble-Public-Page/2','Connection':'close'})
        result=conn.getresponse()
        if result.status!=200:
            raise ValueError(f'Public page returned HTTP {result.status}; no redirects or secondary requests were followed')
        if result.getheader('Content-Encoding','identity').casefold()!='identity':
            raise ValueError('Unexpected compressed public page; no content was processed')
        length=result.getheader('Content-Length')
        if length is not None and (not length.isdecimal() or int(length)>MAX_BYTES):
            raise ValueError('This public page exceeds the 512 KiB text response limit')
        data=bytearray()
        deadline=monotonic()+16
        while monotonic()<deadline:
            block=result.read1(min(32768,MAX_BYTES+1-len(data)))
            if not block:
                if length is not None and len(data)!=int(length):
                    raise ValueError('The public page response was incomplete; no partial answer was used')
                return extract(bytes(data),result.getheader('Content-Type',''),url)
            data.extend(block)
            if len(data)>MAX_BYTES:
                raise ValueError('This public page exceeds the 512 KiB text response limit')
        raise TimeoutError('The public page transferred too slowly; no partial answer was used')
    finally:
        conn.close()


def relevant(page,question):
    terms={w for w in WORDS.findall(question.casefold()) if w not in NOISE}
    def measure(text):
        return len(terms & set(WORDS.findall(text.casefold())))
    ranked=sorted(enumerate(page.passages,1),key=lambda item:-measure(item[1]))
    hit=[part for part in ranked if measure(part[1])][:3]
    if not hit and not terms:
        hit=ranked[:2]
    return tuple(dict(name=page.url,heading=page.title,part=slot,body=part)
                 for slot,part in hit)
