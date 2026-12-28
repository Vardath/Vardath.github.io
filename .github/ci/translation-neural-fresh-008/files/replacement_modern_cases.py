"""New source-only modern holdouts, no expected answer in prompts."""
from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
    pack:str='hymt3'
CASES=(
    Case(1904,0,'Polish','English',"Nie zamawiaj nowej pompy, dopóki serwisant nie sprawdzi starej. Mamy jeszcze dwie zapasowe uszczelki."),
    Case(1905,0,'Romanian','English',"Irina a plătit avansul ieri, dar restul sumei îl va plăti abia după livrare. Nu trimite factura la adresa veche."),
    Case(1906,0,'French','Spanish',"Le concert devait commencer à dix-neuf heures, mais il a été avancé d’une demi-heure. Les billets achetés hier restent valables."),
    Case(1907,0,'Italian','German',"Il medico ha detto a Marta di prendere una compressa dopo cena, non prima. Domani non ne deve prendere due."),
    Case(1908,0,'German','English',"Der Bus fährt nicht mehr über den Marktplatz. Steigen Sie an der dritten Haltestelle aus und gehen Sie nach links."),
    Case(1909,0,'Portuguese','Spanish',"O depósito contém quarenta litros de água potável, não de combustível. A válvula de baixo permanece fechada até segunda-feira."),
    Case(1910,0,'Turkish','English',"Ayşe anahtarı komşusuna bıraktı, ama kapıyı kilitlemesini istemedi. Akşam dönünce anahtarı geri alacak."),
    Case(1911,0,'English','Arabic',"The package weighs less than three kilograms, including the box. Do not add the packing weight a second time."),
    Case(1912,0,'English','Hindi',"The nurse checked the patient's left hand first. The right hand was examined only after the bandage had been removed."),
    Case(1913,0,'Modern Greek','Italian',"Η Μαρία δεν γνώριζε ότι ο αδελφός της είχε ήδη φύγει. Τον περίμενε έξω από τον σταθμό για μισή ώρα."),
    Case(1914,0,'English','Chinese',"Ms. Chen agreed to rent the upstairs room for two weeks, not buy it. The deposit will be refunded when she returns the key."),
    Case(1915,0,'Russian','English',"Вера оставила записку под чашкой, чтобы брат увидел её утром. Она не просила его звонить ночью."),
)
