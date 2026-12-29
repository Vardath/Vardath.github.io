"""Typed successful enqueue response, backwards-compatible as a chat string."""
class Submitted(str):
    def __new__(cls,text,work_id,*,recalled_memories=()):
        obj=super().__new__(cls,text)
        obj.work_id=work_id
        obj.recalled_memories=tuple(recalled_memories)
        return obj
