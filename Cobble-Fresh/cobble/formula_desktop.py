"""Trusted native Win32 form for the checked, integer-only calculator language."""
import json
import re

from .artifact_pipeline import CommandCase
from .formula_build import compile_spec, expression, unique_mapping

FORM=r'''
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>

#define N_FIELDS COBBLE_FIELD_COUNT
#define RUN_ACTION 100
static const char *labels[N_FIELDS] = {COBBLE_NAMES};
static const long long lower[N_FIELDS] = {COBBLE_LOWER};
static const long long upper[N_FIELDS] = {COBBLE_UPPER};
static HWND fields[N_FIELDS], result_box;
static HINSTANCE application;
static int smoke = 0;
int formula_cli(int argc, char **argv);

static int parse(const char *s, long long lo, long long hi, long long *value) {
    char *end = NULL;
    errno = 0;
    *value = strtoll(s, &end, 10);
    return errno == 0 && end != s && *end == '\0' && *value >= lo && *value <= hi;
}
static long long calculate(const long long *values) {
    COBBLE_LOCALS
    return (long long)(COBBLE_EXPRESSION);
}
static void evaluate(void) {
    long long values[N_FIELDS];
    char buffer[96];
    for (int i=0; i<N_FIELDS; ++i) {
        if (GetWindowTextLengthA(fields[i])>=(int)sizeof(buffer)-1) {
            SetWindowTextA(result_box,"Invalid input"); return;
        }
        buffer[0]=0;
        GetWindowTextA(fields[i],buffer,sizeof(buffer));
        if (!parse(buffer,lower[i],upper[i],&values[i])) {
            SetWindowTextA(result_box,"Invalid input"); return;
        }
    }
    snprintf(buffer,sizeof(buffer),"%lld",calculate(values));
    SetWindowTextA(result_box,buffer);
}
static HWND item(HWND parent,const char *kind,const char *text,DWORD style,int x,int y,int w,int h,INT_PTR id) {
    return CreateWindowExA(0,kind,text,WS_CHILD|WS_VISIBLE|style,x,y,w,h,parent,
                           (HMENU)id,application,NULL);
}
static LRESULT CALLBACK route(HWND window,UINT message,WPARAM wparam,LPARAM lparam) {
    if (message==WM_CREATE) {
        char limits[140];
        for (int i=0;i<N_FIELDS;++i) {
            snprintf(limits,sizeof(limits),"%s (%lld to %lld)",labels[i],lower[i],upper[i]);
            if (!item(window,"STATIC",limits,0,16,16+i*32,220,22,0)) return -1;
            fields[i]=item(window,"EDIT","",WS_BORDER|WS_TABSTOP|ES_AUTOHSCROLL,245,12+i*32,150,24,200+i);
            if (!fields[i]) return -1;
        }
        if (!item(window,"BUTTON","Calculate",BS_DEFPUSHBUTTON|WS_TABSTOP,16,16+N_FIELDS*32,105,28,RUN_ACTION))
            return -1;
        result_box=item(window,"STATIC","",0,140,20+N_FIELDS*32,245,24,0);
        return result_box ? 0 : -1;
    }
    if (message==WM_COMMAND && LOWORD(wparam)==RUN_ACTION) { evaluate(); return 0; }
    if (message==WM_DESTROY) { if (!smoke) PostQuitMessage(0); return 0; }
    return DefWindowProcA(window,message,wparam,lparam);
}
int main(int argc,char **argv) {
    smoke = argc>1 && strcmp(argv[1],"--gui-smoke")==0;
    if (argc>1 && !smoke) return formula_cli(argc,argv);
    if (smoke && argc!=N_FIELDS+2) return 2;
    application=GetModuleHandleA(NULL);
    WNDCLASSA wc = {0};
    wc.lpfnWndProc=route;
    wc.hInstance=application;
    wc.hCursor=LoadCursorA(NULL,IDC_ARROW);
    wc.hbrBackground=(HBRUSH)(ULONG_PTR)(COLOR_WINDOW+1);
    wc.lpszClassName="CobbleCheckedCalculator";
    if (!RegisterClassA(&wc)) { fputs("Native window class failed\n",stderr); return 1; }
    HWND window=CreateWindowExA(0,wc.lpszClassName,COBBLE_CAPTION,WS_OVERLAPPEDWINDOW,
                    CW_USEDEFAULT,CW_USEDEFAULT,430,110+N_FIELDS*32,NULL,NULL,application,NULL);
    if (!window) { fputs("Native calculator window failed\n",stderr); return 1; }
    ShowWindow(window,SW_SHOW);
    UpdateWindow(window);
    if (smoke) {
        char value[96] = {0};
        for (int i=0;i<N_FIELDS;++i) SetWindowTextA(fields[i],argv[i+2]);
        SendMessageA(window,WM_COMMAND,(WPARAM)RUN_ACTION,0);
        GetWindowTextA(result_box,value,sizeof(value));
        printf("%s\n",value);
        DestroyWindow(window);
        return 0;
    }
    MSG message;
    BOOL next;
    while ((next=GetMessageA(&message,NULL,0,0))>0) {
        if (!IsDialogMessageA(window,&message)) { TranslateMessage(&message); DispatchMessageA(&message); }
    }
    return next<0 ? 1 : (int)message.wParam;
}
'''


def compile_desktop_form(raw):
    name,cli,cases=compile_spec(raw)
    parsed=json.loads(raw,object_pairs_hook=unique_mapping)
    inputs=parsed['inputs']
    locations={item['name']:(i,item['min'],item['max']) for i,item in enumerate(inputs)}
    formula=expression(parsed['formula'],locations).code
    macros={
        'COBBLE_FIELD_COUNT':str(len(inputs)),
        'COBBLE_NAMES':','.join(json.dumps(row['name']) for row in inputs),
        'COBBLE_LOWER':','.join(f"{row['min']}LL" for row in inputs),
        'COBBLE_UPPER':','.join(f"{row['max']}LL" for row in inputs),
        'COBBLE_LOCALS':'(void)values; '+' '.join(f'long long v{i}=values[{i}];' for i in range(len(inputs)) if re.search(rf'\bv{i}\b',formula)),
        'COBBLE_EXPRESSION':formula,
        'COBBLE_CAPTION':json.dumps(name.replace('_',' ').title()),
    }
    for macro,value in macros.items():
        FORM_count=FORM.count(macro)
        if FORM_count!=1:
            raise ValueError('Unexpected trusted Win32 source layout')
    source=FORM
    for macro,value in macros.items():
        source=source.replace(macro,value,1)
    cli=cli.replace('int main(int argc,char** argv)','int formula_cli(int argc,char** argv)',1)
    if 'int formula_cli' not in cli:
        raise ValueError('Expected the checked formula entry point')
    native=tuple(case for case in cases if case.arguments)
    extra=[]
    for check in parsed['examples'][:4]:
        extra.append(CommandCase(('--gui-smoke',*map(str,check['args'])),str(check['expected'])+'\n'))
    return name,cli,source,native+tuple(extra)
