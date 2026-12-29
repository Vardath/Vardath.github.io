"""Author a bounded native-launch Windows records app from an explicit form request."""
import csv
from io import StringIO
import re
from zipfile import ZIP_DEFLATED, ZipFile

HEAD=re.compile(r'(?i)^(?:(?:please|can you|could you) )?(?:build|create|make) (?:a )?(?:windows )?'
                r'(?:records? app|record tracker) (?:called|named) ["\']([A-Z0-9][A-Z0-9 _-]{0,39})["\'] with (.+)$',re.S)
CSV_APP=re.compile(r"(?i)^(?:(?:please|can you|could you) )?(?:build|create|make) (?:a )?(?:windows )?"
                   r"(?:records? app|record tracker) (?:called|named) [\"']([A-Z0-9][A-Z0-9 _-]{0,39})[\"'] "
                   r"from [\"']?([A-Z0-9][A-Z0-9 _. -]{0,100}\.csv)[\"']?[.!]?$" )
FIELD=re.compile(r'(?i)(?:and )?(text|integer|choice) ([A-Z][A-Z0-9 _-]{0,25}?)(?:\s*\(([^()]*)\))?')
END=re.compile(r'(?i)\s*[.!]?\s*(?:save records locally[.!]?\s*)?(?:let me search saved records[.!]?\s*)?'
               r'(?:let me edit and (?:remove|delete) saved records[.!]?\s*)?$')
WRITE_PASS='COBBLE_RECORDS_WRITE_PASS'
READ_PASS='COBBLE_RECORDS_REOPEN_PASS'


def record_request(request):
    matched=HEAD.fullmatch(request.strip())
    if matched is None:
        return None
    title,body=matched.groups()
    suffix=END.search(body)
    body=body[:suffix.start()]
    entries=[]
    for field in body.split(','):
        chosen=FIELD.fullmatch(field.strip())
        if chosen is None:
            raise ValueError('List fields as text Label, integer Label (0 to 999), or choice Label (First|Second)')
        kind,label,detail=chosen.groups()
        kind=kind.casefold(); choices=()
        if kind=='integer':
            bounds=re.fullmatch(r'(-?\d{1,8})\s+to\s+(-?\d{1,8})',detail or '',re.I)
            if bounds is None:
                raise ValueError('An integer field needs an explicit lower and upper bound')
            choices=tuple(int(x) for x in bounds.groups())
            if choices[0]>=choices[1]:
                raise ValueError('An integer field needs two distinct bounds in ascending order')
        elif kind=='choice':
            choices=tuple(v.strip() for v in (detail or '').split('|'))
            if (not 2<=len(choices)<=8 or not all(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _-]{0,22}',v) for v in choices)
                    or len({v.casefold() for v in choices})!=len(choices)):
                raise ValueError('A choice field needs two to eight distinct named options separated by |')
        elif detail:
            raise ValueError('A text field does not use numeric limits or choices')
        entries.append((kind,label,choices))
    if not 2<=len(entries)<=6 or len({label.casefold() for _,label,_ in entries})!=len(entries):
        raise ValueError('Use two to six fields with distinct labels')
    if not any(row[0]=='text' for row in entries):
        raise ValueError('Include a text field to identify and search each record')
    return re.sub(r'[- ]+','_',title.casefold()),title,tuple(entries)


def record_csv_request(root,request):
    match=CSV_APP.fullmatch(request.strip())
    if match is None:
        return None
    title,filename=match.groups()
    source=root/filename
    if (not source.is_file() or source.is_symlink() or source.resolve(strict=True)!=source):
        raise ValueError('Choose an ordinary local CSV file inside this project')
    with source.open('rb') as handle:
        data=handle.read(2*1024*1024+1)
    if len(data)>2*1024*1024:
        raise ValueError('The CSV exceeds the 2 MiB limit for a local records app')
    lines=csv.reader(StringIO(data.decode('utf-8-sig',errors='strict'),newline=''),strict=True)
    schema=next(lines,[])
    if (not 2<=len(schema)<=6 or not all(1<=len(label)<=30 and label.strip() and label.isprintable() for label in schema)
            or len({label.strip().casefold() for label in schema})!=len(schema)):
        raise ValueError('The CSV header needs two to six readable, distinct field names')
    seed=[]
    for row in lines:
        if (len(seed)>=4000 or len(row)!=len(schema) or any(len(v)>200 or (v and not v.isprintable()) for v in row)):
            raise ValueError('Use up to 4,000 rows with the same columns and single-line cells of up to 200 characters')
        seed.append(tuple(row))
    fields=tuple(('csv_text',label,()) for label in schema)
    return re.sub(r'[- ]+','_',title.casefold()),title,fields,tuple(seed)


PROGRAM=r'''
import json
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import sys


def validate(values):
    if len(values)!=len(FIELDS):
        raise ValueError('Every field needs a value.')
    clean=[]
    for value,(kind,label,options) in zip(values,FIELDS):
        if kind=='csv_text':
            if len(value)>200 or (value and not value.isprintable()):
                raise ValueError(label+' needs up to 200 readable characters.')
            clean.append(value)
            continue
        value=value.strip()
        if kind=='text':
            if not value or len(value)>200 or not value.isprintable():
                raise ValueError(label+' needs 1 to 200 readable characters.')
            clean.append(value)
        elif kind=='integer':
            if not re.fullmatch(r'-?[0-9]{1,9}',value) or not options[0]<=int(value)<=options[1]:
                raise ValueError(f'{label} must be an integer from {options[0]} to {options[1]}.')
            clean.append(int(value))
        elif value not in options:
            raise ValueError('Choose a listed option for '+label+'.')
        else:
            clean.append(value)
    if not any(str(value).strip() for value in clean):
        raise ValueError('Enter at least one value before saving.')
    return clean


class Records:
    def __init__(self, database):
        self.database=database
        with closing(sqlite3.connect(database)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS entries (id INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS form (identity TEXT NOT NULL)')
            stamp=json.dumps(FIELDS,ensure_ascii=False,separators=(',',':'))
            stored=db.execute('SELECT identity FROM form').fetchone()
            if stored and stored[0]!=stamp:
                raise ValueError('This data file belongs to a different form. No records were changed.')
            if not stored:
                db.execute('INSERT INTO form VALUES (?)',(stamp,))
                db.executemany('INSERT INTO entries(body) VALUES (?)',
                               ((json.dumps(row,ensure_ascii=False),) for row in SEED))

    def add(self,values):
        row=validate(values)
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute('INSERT INTO entries(body) VALUES (?)',(json.dumps(row,ensure_ascii=False),))
        return row

    def find_entries(self, term=''):
        with closing(sqlite3.connect(self.database)) as db:
            rows=[(row[0],json.loads(row[1])) for row in db.execute('SELECT id,body FROM entries ORDER BY id DESC')]
        needle=term.casefold()
        return [(ident,row) for ident,row in rows
                if not needle or any(needle in str(value).casefold() for value in row)]

    def find(self, term=''):
        return [row for _,row in self.find_entries(term)]

    def edit(self, ident, previous, values):
        row=validate(values)
        with closing(sqlite3.connect(self.database)) as db, db:
            actual=db.execute('UPDATE entries SET body=? WHERE id=? AND body=?',
                              (json.dumps(row,ensure_ascii=False),ident,json.dumps(previous,ensure_ascii=False)))
            if actual.rowcount!=1:
                raise ValueError('This record changed since it was opened. Search again before editing.')
        return row

    def delete(self, ident, previous):
        with closing(sqlite3.connect(self.database)) as db, db:
            actual=db.execute('DELETE FROM entries WHERE id=? AND body=?',
                              (ident,json.dumps(previous,ensure_ascii=False)))
            if actual.rowcount!=1:
                raise ValueError('This record changed since it was shown. Search again before removing.')


class Window:
    def __init__(self, root, records):
        import tkinter as tk
        from tkinter import messagebox, ttk
        self.root,self.records=root,records
        self.entries={}
        self.edit_target=None
        self.confirm_remove=lambda:messagebox.askyesno(
            'Remove this record?', 'Remove the selected record from this app?',parent=self.root)
        root.title(TITLE)
        root.minsize(440,320)
        holder=ttk.Frame(root,padding=14)
        holder.pack(fill='both',expand=True)
        holder.columnconfigure(1,weight=1)
        self.values=[]
        for i,(kind,label,options) in enumerate(FIELDS):
            ttk.Label(holder,text=label).grid(row=i,column=0,sticky='w',padx=(0,10),pady=3)
            var=tk.StringVar()
            if kind=='choice':
                widget=ttk.Combobox(holder,textvariable=var,values=options,state='readonly')
            else:
                widget=ttk.Entry(holder,textvariable=var)
            widget.grid(row=i,column=1,sticky='ew',pady=3)
            self.values.append(var)
        n=len(FIELDS)
        self.save=ttk.Button(holder,text='Save record',command=self.submit)
        self.save.grid(row=n,column=0,sticky='ew',pady=(7,3))
        self.clear=ttk.Button(holder,text='Clear form',command=self.reset)
        self.clear.grid(row=n,column=1,sticky='w',pady=(7,3))
        self.notice=tk.StringVar()
        ttk.Label(holder,textvariable=self.notice,wraplength=420).grid(row=n+1,column=0,columnspan=2,sticky='w',pady=4)
        self.term=tk.StringVar()
        ttk.Label(holder,text='Search records').grid(row=n+2,column=0,sticky='w',padx=(0,10))
        ttk.Entry(holder,textvariable=self.term).grid(row=n+2,column=1,sticky='ew')
        names=tuple('field'+str(i) for i in range(n))
        self.table=ttk.Treeview(holder,columns=names,show='headings',height=8,selectmode='browse')
        for field,(_,label,_) in zip(names,FIELDS):
            self.table.heading(field,text=label)
            self.table.column(field,width=100,stretch=True)
        self.table.grid(row=n+3,column=0,columnspan=2,sticky='nsew',pady=(8,0))
        holder.rowconfigure(n+3,weight=1)
        self.edit=ttk.Button(holder,text='Edit selected',command=self.begin_edit)
        self.edit.grid(row=n+4,column=0,sticky='ew',pady=(7,0))
        self.remove=ttk.Button(holder,text='Remove selected',command=self.remove_selected)
        self.remove.grid(row=n+4,column=1,sticky='w',pady=(7,0))
        self.term.trace_add('write',lambda *_:self.refresh())
        self.refresh()

    def reset(self):
        self.edit_target=None
        self.save.configure(text='Save record')
        for v in self.values:
            v.set('')

    def refresh(self):
        for old in self.table.get_children():
            self.table.delete(old)
        self.entries={}
        for ident,row in self.records.find_entries(self.term.get().strip()):
            key=str(ident)
            self.entries[key]=row
            self.table.insert('','end',iid=key,values=row)

    def selected(self):
        chosen=self.table.selection()
        if len(chosen)!=1 or chosen[0] not in self.entries:
            self.notice.set('Select a record first.')
            return None
        return int(chosen[0]),self.entries[chosen[0]]

    def begin_edit(self):
        chosen=self.selected()
        if chosen is None:
            return
        self.edit_target=chosen
        for field,value in zip(self.values,chosen[1]):
            field.set(str(value))
        self.save.configure(text='Save changes')
        self.notice.set('Editing the selected record.')

    def remove_selected(self):
        chosen=self.selected()
        if chosen is None or not self.confirm_remove():
            return
        try:
            self.records.delete(*chosen)
        except (ValueError,sqlite3.Error) as exc:
            self.notice.set(str(exc))
            self.refresh()
            return
        if self.edit_target and self.edit_target[0]==chosen[0]:
            self.reset()
        self.refresh()
        self.notice.set('Record removed.')

    def submit(self):
        try:
            values=[v.get() for v in self.values]
            if self.edit_target:
                self.records.edit(*self.edit_target,values)
                message='Record updated.'
            else:
                self.records.add(values)
                message='Record saved.'
        except (ValueError,sqlite3.Error) as exc:
            self.notice.set(str(exc))
            return
        self.notice.set(message)
        self.reset()
        self.refresh()


def exercise(app,mode):
    previous=[list(row) for row in reversed(SEED)]
    labels=['CobbleAlpha','CobbleBravo']
    in_seed=[str(value).casefold() for row in SEED for value in row]
    suffix=0
    while any(label.casefold() in cell for label in labels for cell in in_seed):
        suffix+=1
        labels=['CobbleAlpha'+str(suffix),'CobbleBravo'+str(suffix)]
    samples=[[labels[i] if kind in ('text','csv_text') else str(options[i])
              for kind,label,options in FIELDS] for i in (0,1)]
    row=validate(samples[0]); other=validate(samples[1])
    if mode=='--acceptance-write':
        app.save.invoke()
        assert app.notice.get()!='Record saved.' and app.records.find()==previous
        for index,(kind,label,options) in enumerate(FIELDS):
            if kind=='integer':
                for variable,value in zip(app.values,samples[0]):
                    variable.set(value)
                app.values[index].set(str(options[1]+1))
                app.save.invoke()
                assert app.notice.get().startswith(label+' must be an integer') and app.records.find()==previous
                break
        for sample in samples:
            for variable,value in zip(app.values,sample):
                variable.set(value)
            app.save.invoke()
            assert app.notice.get()=='Record saved.'
        assert app.records.find()==[other,row]+previous
        assert not any(v.get() for v in app.values)
        print('COBBLE_RECORDS_WRITE_PASS')
    else:
        assert app.records.find()==[other,row]+previous
        for variable,value in zip(app.values,samples[0]):
            variable.set(value)
        app.clear.invoke()
        assert not any(v.get() for v in app.values)
        app.term.set(labels[0])
        app.root.update()
        rows=app.table.get_children()
        assert len(rows)==1 and [str(v) for v in app.table.item(rows[0],'values')]==[str(v) for v in row]
        assert len(app.records.find())==2+len(SEED)
        app.table.selection_set(rows[0])
        app.edit.invoke()
        assert app.edit_target is not None
        field=next(i for i,(kind,_,_) in enumerate(FIELDS) if kind in ('text','csv_text'))
        replacement=labels[0]+' edited'
        app.values[field].set(replacement)
        app.save.invoke()
        assert app.notice.get()=='Record updated.'
        observed=Records(app.records.database).find(replacement)
        assert len(observed)==1 and replacement==observed[0][field]
        edit_row=app.table.get_children()[0]
        app.table.selection_set(edit_row)
        app.edit.invoke()
        app.values[field].set(labels[0])
        app.save.invoke()
        assert app.records.find()==[other,row]+previous
        app.term.set('')
        scratch=[labels[0]+' temporary' if kind in ('text','csv_text') else part
                 for part,(kind,_,_) in zip(samples[0],FIELDS)]
        for var,value in zip(app.values,scratch):
            var.set(value)
        app.save.invoke()
        app.term.set(scratch[field])
        app.table.selection_set(app.table.get_children()[0])
        app.confirm_remove=lambda:False
        app.remove.invoke()
        assert len(app.records.find(scratch[field]))==1
        app.confirm_remove=lambda:True
        app.remove.invoke()
        assert app.notice.get()=='Record removed.'
        assert Records(app.records.database).find()==[other,row]+previous
        print('COBBLE_RECORDS_REOPEN_PASS')


def main():
    import tkinter as tk
    mode=sys.argv[1] if len(sys.argv)==2 else ''
    acceptance=mode in ('--acceptance-write','--acceptance-reopen')
    database=Path(sys.argv[0]).resolve().parent/('acceptance-records.sqlite' if acceptance else 'saved-records.sqlite')
    if mode=='--acceptance-write' and database.exists():
        raise ValueError('The separate acceptance data already exists')
    app=Window(tk.Tk(),Records(database))
    if acceptance:
        try:
            app.root.update()
            exercise(app,mode)
        finally:
            app.root.destroy()
    else:
        app.root.mainloop()


if __name__=='__main__':
    main()
'''


def author_records(path,title,fields,seed=()):
    source=f'TITLE = {title!r}\nFIELDS = {fields!r}\nSEED = {seed!r}\n'+PROGRAM
    compile(source,'record_app.py','exec',dont_inherit=True)
    with ZipFile(path,'x',compression=ZIP_DEFLATED) as archive:
        archive.writestr('__main__.py',source.encode('utf-8'))
