"""Typed successful enqueue response, backwards-compatible as a chat string."""
class Submitted(str):
    def __new__(cls,text,work_id):
        obj=super().__new__(cls,text)
        obj.work_id=work_id
        return obj
