"""Fresh source-only modern holdouts; evaluator-only semantic references remain outside the app."""
from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
    pack:str="hymt3"
CASES=(
    Case(2006,0,"English","Chinese (Han (Traditional variant))","We can collect the keys on Thursday, but please do not sign the contract until the owner has corrected the address.","multilingual"),
)
