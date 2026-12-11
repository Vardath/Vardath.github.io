"""Trusted batch-estimator driver and reviewed pure C function envelope."""
import re

DRIVER=r'''
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
long long estimate_minutes(long long jobs, long long minutes);
static int number(const char *src, long long *value) {
    char *end = NULL;
    errno = 0;
    *value = strtoll(src, &end, 10);
    return errno == 0 && end != src && *end == '\0' && *value >= 0 && *value <= 1000000;
}
int main(int argc, char **argv) {
    long long jobs, minutes, total;
    if (argc != 3 || !number(argv[1], &jobs) || !number(argv[2], &minutes)) {
        fputs("Expected two integers in the range 0 to 1000000.\n", stderr);
        return 2;
    }
    total = estimate_minutes(jobs, minutes);
    if (total < 0 || total > 1000000000000LL) {
        fputs("The estimator returned an invalid duration.\n", stderr);
        return 3;
    }
    printf("%lld:%02lld\n", total / 60, total % 60);
    return 0;
}
'''
ALLOWED={'FileAST','FuncDef','Decl','TypeDecl','IdentifierType','FuncDecl','ParamList','Compound',
         'If','Return','BinaryOp','ID','Constant','UnaryOp'}


def inspect(source):
    if len(source)>2400 or '#' in source:
        raise ValueError('Proposed source exceeded pure-function scope')
    from pycparser import c_ast, c_parser
    try:
        ast=c_parser.CParser().parse(source)
    except c_parser.ParseError as error:
        raise ValueError(f'Pure function parse failed: {error}') from error
    if len(ast.ext)!=1 or type(ast.ext[0]) is not c_ast.FuncDef:
        raise ValueError('Expected exactly one function')
    func=ast.ext[0]
    if func.decl.name!='estimate_minutes':
        raise ValueError('Unexpected function name')
    def valid_type(t,expect_name):
        return (type(t) is c_ast.TypeDecl and t.declname==expect_name and
                type(t.type) is c_ast.IdentifierType and t.type.names==['long','long'])
    signature=func.decl.type
    if (type(signature) is not c_ast.FuncDecl or not valid_type(signature.type,'estimate_minutes')
            or type(signature.args) is not c_ast.ParamList or len(signature.args.params)!=2
            or any(not valid_type(item.type,name) for item,name in
                   zip(signature.args.params,('jobs','minutes')))):
        raise ValueError('Expected fixed signed 64-bit two-argument interface')
    def walk(node):
        if type(node).__name__ not in ALLOWED:
            raise ValueError(f'Unsupported source node: {type(node).__name__}')
        if type(node) is c_ast.ID and node.name not in ('jobs','minutes'):
            raise ValueError('Unexpected symbol use')
        if type(node) is c_ast.Constant and not re.fullmatch('[0-9]{1,7}(?:LL)?',node.value):
            raise ValueError('Unsupported value')
        if type(node) is c_ast.BinaryOp and node.op not in ('*','<','>','<=','>=','==','!=','||','&&'):
            raise ValueError('Unexpected arithmetic boundary')
        if type(node) is c_ast.UnaryOp and (node.op!='-' or type(node.expr) is not c_ast.Constant):
            raise ValueError('Unexpected unary expression')
        if type(node) is c_ast.Decl and node.name not in ('jobs','minutes','estimate_minutes'):
            raise ValueError('Unexpected declaration')
        for _, child in node.children():
            walk(child)
    walk(ast)

