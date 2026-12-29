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
    Case(2103,2019,"English","Macedonian","The boy left his muddy boots outside the door, not inside. He collected them after the rain stopped."),
    Case(2104,2011,"English","Burmese","The green ferry reached the western dock before noon. The mechanic waited on board while the passengers disembarked."),
    Case(2105,2005,"English","Turkish","Although the concert began late, nobody left the hall. The audience was offered water rather than juice."),
    Case(2106,2008,"English","Swahili","The woman gave each student one orange, but the two oldest students received an extra pear."),
    Case(2107,2033,"English","Amharic","Leave the two wet towels on the balcony. Bring only the dry towel into the bathroom.","multilingual"),
    Case(2108,2037,"English","Catalan","The library allows each reader to borrow one tablet without charge. A fee applies only if the tablet is damaged."),
    Case(2109,2038,"English","Cebuano","The farmer repaired both baskets before lunch, but she took only the larger basket to the market. The smaller basket was left outside to dry."),
    Case(2110,2039,"English","Croatian","The grocer weighed the plums without their wooden crate. The peaches had already been paid for by the man waiting at the door."),
    Case(2111,2032,"English","Afrikaans","The green scarf belongs to the older sister, but the gloves belong to her aunt. Neither is being sold."),
    Case(2112,2035,"English","Belarusian","The eastern road is closed to buses, but cyclists may still use it. Trucks must take the northern road instead."),
    Case(2113,2054,"Finnish","English","Sari löysi kolme avainta laatikosta. Hän antoi yhden naapurilleen ja pani kaksi takaisin laatikkoon."),
    Case(2114,2040,"English","Esperanto","Please send the corrected diagram, not the first sketch, to the western office. Keep the original in your folder."),
    Case(2115,2041,"English","Fijian","The visitors brought their own plates, and the host provided fresh fruit. Nobody was asked to pay for it.","multilingual"),
    Case(2116,2055,"Polish","English","Lekarz poprosił pacjentkę, żeby nie piła kawy przez cztery godziny. Wodę mogła pić aż do południa."),
    Case(2117,2042,"English","Galician","The clinic closes between noon and two each weekday. On Sunday it stays open until three."),
    Case(2118,2081,"Modern Greek","English","Η Άννα πήγε στο μουσείο για να δει την έκθεση. Όταν έφτασε, έμαθε ότι το είχαν κλείσει λόγω διακοπής ρεύματος."),
)
