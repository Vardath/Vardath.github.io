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
    Case(2032,0,"English","Afrikaans","The red bicycle belongs to the younger brother, but the helmet belongs to his cousin. Neither is for sale."),
    Case(2033,0,"English","Amharic","Please leave the two empty bottles on the kitchen table. Take only the full bottle to the upstairs room."),
    Case(2034,0,"English","Azerbaijani","The swimming pool opens at six in the morning on weekdays and at nine on weekends. Children under twelve must come with an adult."),
    Case(2035,0,"English","Belarusian","The older bridge is closed to trucks, but pedestrians may still cross it. Cars must use the new bridge upstream."),
    Case(2036,0,"English","Bosnian","The nurse found the missing glasses inside the blue coat. She returned them to the patient before he left the hospital.","multilingual"),
    Case(2037,0,"English","Catalan","The notice says that each visitor may borrow one umbrella for free. Two euros will be charged only if it is not returned."),
    Case(2038,0,"English","Cebuano","The fisherman repaired both nets before sunrise, but he took only the smaller net on the boat. The larger one was left drying."),
    Case(2039,0,"English","Croatian","The fruit seller weighed the pears without the basket. The apples had already been paid for by the woman who was waiting outside."),
    Case(2040,0,"English","Esperanto","Please send the revised map, not the original drawing, to the northern office. Keep a copy on your own computer."),
    Case(2041,0,"English","Fijian","The guests brought their own cups, and the host provided drinking water. Nobody was asked to pay for it.","multilingual"),
    Case(2042,0,"English","Galician","The shop closes for lunch between one and three every weekday. On Saturday it remains open until four."),
    Case(2043,0,"English","Haitian","The driver stopped because the road was flooded, not because the engine had failed. The passengers continued on foot."),
    Case(2044,0,"English","Hausa","The farmer planted seven rows of beans before the rain. Only two rows of maize were planted afterwards.","multilingual"),
    Case(2045,0,"English","Igbo","The child borrowed a pencil from her friend. She lost it that afternoon and promised to buy a replacement.","multilingual"),
    Case(2046,0,"English","Icelandic","The museum allows photographs without a flash, except in the room upstairs. That room is reserved for fragile manuscripts."),
    Case(2047,0,"English","Khmer","The first ferry leaves at half past seven. The return trip is free for passengers who bought a ticket in the morning."),
    Case(2048,0,"French","German","La veille de son départ, Léa a laissé les deux clés à sa sœur. Elle lui a demandé de n'ouvrir que la porte du jardin."),
    Case(2049,0,"German","Spanish","Der Zug fuhr erst um halb zehn ab, obwohl er schon um neun am Bahnsteig stand. Niemand musste ein neues Ticket kaufen."),
    Case(2050,0,"Spanish","Portuguese","No lleves la caja al segundo piso hasta que llegue el ascensorista. La caja de madera es más pesada que la de cartón."),
    Case(2051,0,"Italian","French","La madre prestò il cappotto alla figlia minore, non alla maggiore. Le chiese di restituirlo entro domenica sera."),
    Case(2052,0,"Portuguese","English","O funcionário não encontrou a fatura na gaveta, mas achou duas cópias na impressora. Entregou apenas uma ao cliente."),
    Case(2053,0,"Dutch","English","Het museum opent pas om elf uur op maandag. De bezoekers die vroeg aankomen, kunnen gratis in de tuin wachten."),
    Case(2054,0,"Finnish","English","Kaisa osti kolme omenaa ja kaksi päärynää. Hän antoi yhden omenan veljelleen, mutta piti kaikki päärynät itse."),
    Case(2055,0,"Polish","English","Pielęgniarka poprosiła pacjenta, żeby nie jadł niczego przez sześć godzin. Wodę mógł pić aż do ósmej rano."),
)
