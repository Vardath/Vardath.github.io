"""Conservative intent and source binding for extending a finished original song.

Staged candidate: no external file intake, no music generation, no chat routing
change until the source verification and native production tests are integrated.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re

WORDS = {"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,
         "eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12,"fifteen":15,
         "twenty":20,"thirty":30,"forty":40,"sixty":60}
AMOUNT = r"(?:\d+(?:\.\d+)?|" + "|".join(WORDS) + r")"
UNIT = r"(?:seconds?|secs?|minutes?|mins?|hours?|hrs?)"
DURATION = re.compile(r"\b("+AMOUNT+r")\s*[- ]?\s*("+UNIT+r")\b",re.I)

@dataclass(frozen=True)
class ExtensionIntent:
    seconds: int
    mode: str                         # total or additional
    source_hint: str                  # label only; not a filesystem path
    def target(self, original_seconds: int) -> int:
        if type(original_seconds) is not int or original_seconds <= 0:
            raise ValueError("Original duration requires verification")
        result = self.seconds + original_seconds if self.mode == "additional" else self.seconds
        if result <= original_seconds:
            raise ValueError("Requested extension must be longer than the original")
        return result

def recognize(text: str) -> ExtensionIntent | None:
    """Conservative commands; return None for questions/advice/new compositions.

    A recognized but ambiguous extension raises an actionable clarification,
    instead of accidentally routing into the ordinary new-composition workflow.
    """
    if not isinstance(text,str) or not text.strip(): return None
    s=text.strip()
    if s[0] in "\"'“‘`":return None
    s=re.sub(r"^(?:@?(?:cobble|receptionist)\s*[,!:–-]\s*|i\s+(?:want|need)\s+you\s+to\s+)", "",s,flags=re.I)
    s=re.sub(r"^(?:(?:can|could|would)\s+you\s+)?(?:please\s+)?", "",s,flags=re.I)
    if re.search(r"\b(?:video|movie|player|browser|software|application|code|tutorial|explain|how to)\b", s,re.I):return None
    if re.match(r"^(?:extend|lengthen)\b",s,re.I):
        if not re.search(r"\b(?:song|track|instrumental|music|composition|soundtrack|it|this|that)\b",s,re.I):return None
    elif re.match(r"^make\s+(?:my\s+|the\s+|this\s+|that\s+|it\b)",s,re.I):
        if not re.search(r"\b(?:song|track|instrumental|music|composition|soundtrack|it)\b",s,re.I) or not re.search(r"\b(?:longer|extended|previous|finished|existing|original)\b",s,re.I):return None
    elif re.match(r"^add\b",s,re.I):
        if not re.search(r"\b(?:song|track|instrumental|music|composition|soundtrack)\b",s,re.I):return None
        if not re.match(r"^add\s+(?:another\s+)?"+AMOUNT+r"\s*[- ]?\s*"+UNIT+r"\s+(?:(?:more|of music)\s+)?to\b",s,re.I):return None
    else:return None
    found=list(DURATION.finditer(s))
    if len(found)!=1:raise ValueError("Specify one requested total or additional duration for the extension")
    m=found[0];raw,unit=m.groups();unit=unit.lower()
    try:n=Decimal(WORDS[raw.lower()]) if raw.lower() in WORDS else Decimal(raw)
    except InvalidOperation as e:raise ValueError("Invalid duration") from e
    n*=3600 if unit.startswith("h") else 60 if unit.startswith("m") else 1
    if not n.is_finite() or n<=0 or n!=n.to_integral_value():raise ValueError("Specify a positive whole-second duration")
    before,after=s[:m.start()],s[m.end():]
    add=bool(re.match(r"^add\b",s,re.I) or re.search(r"\b(?:by|another|additional|extra)\s*$",before,re.I) or re.match(r"\s*(?:more|longer)\b",after,re.I))
    total=bool(re.search(r"\b(?:to|total|up to)\s*$",before,re.I) or re.match(r"\s*(?:in total|total|long\b)",after,re.I))
    if add and total:raise ValueError("Clarify whether the duration is total or additional")
    # 'extend my song 5 minutes' could mean either.
    if not add and not total:raise ValueError("Specify total length, or how much time to add")
    hint=s[:m.start()].strip(" -,:") if not re.match(r"^add\b",s,re.I) else after.strip(" -,:")
    return ExtensionIntent(int(n),"additional" if add else "total",hint)

@dataclass(frozen=True)
class Source:
    request_id: int
    project: str
    chat_id: str
    title: str
    provenance: str
    seconds: int
    scope_sha256: str
    receipt_sha256: str

def select_source(sources, *, project, chat_id, explicit_request_id=None):
    """Select from trusted, previously verified project records only.

    Never choose a source from another project/thread or fall back to arbitrary
    path matching. Authorization of uploaded material is separate.
    """
    if not isinstance(project,str) or project in ("","(general)") or not isinstance(chat_id,str) or not chat_id:
        raise ValueError("Select the original composition's project and conversation")
    if explicit_request_id is not None and (type(explicit_request_id) is not int or explicit_request_id<1):
        raise ValueError("Invalid source request identity")
    scoped=[s for s in sources if isinstance(s,Source) and s.project==project and s.chat_id==chat_id]
    if explicit_request_id is not None:scoped=[s for s in scoped if s.request_id==explicit_request_id]
    if len(scoped)!=1:raise ValueError("Identify exactly which completed original composition to extend")
    s=scoped[0]
    if (s.provenance!="cobble-original" or type(s.request_id) is not int or s.request_id<1
        or type(s.seconds) is not int or s.seconds<=0 or not s.title.strip()
        or not all(isinstance(h,str) and re.fullmatch(r"[0-9a-f]{64}",h) for h in (s.scope_sha256,s.receipt_sha256))):
        raise ValueError("Original composition provenance or receipt is unverified")
    return s
