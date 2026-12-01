import re, os, functools
SYM='/usr/share/kicad/symbols'
def tokenize(s):
    i=0;n=len(s)
    while i<n:
        c=s[i]
        if c in '()': yield c; i+=1
        elif c.isspace(): i+=1
        elif c=='"':
            j=i+1; buf=[]
            while s[j]!='"':
                if s[j]=='\\': buf.append(s[j:j+2]); j+=2
                else: buf.append(s[j]); j+=1
            yield ('S',''.join(buf)); i=j+1
        else:
            j=i
            while j<n and not s[j].isspace() and s[j] not in '()': j+=1
            yield s[i:j]; i=j
def parse(s):
    st=[[]]
    for t in tokenize(s):
        if t=='(': st.append([])
        elif t==')': x=st.pop(); st[-1].append(x)
        else: st[-1].append(t)
    return st[0][0]
def dump(x, ind=0):
    if isinstance(x, tuple): 
        return '"'+x[1]+'"'
    if isinstance(x, str): return x
    inner=' '.join(dump(e) for e in x)
    return '('+inner+')'
@functools.lru_cache(None)
def load_lib(lib):
    t=parse(open(f'{SYM}/{lib}.kicad_sym').read())
    return {e[1][1]:e for e in t[1:] if isinstance(e,list) and e[0]=='symbol'}
def sval(x): return x[1] if isinstance(x,tuple) else x
def get_symbol(lib,name):
    syms=load_lib(lib); s=syms[name]
    ext=[e for e in s if isinstance(e,list) and e[0]=='extends']
    if ext:
        parent=get_symbol(lib, sval(ext[0][1]))
        props=[e for e in s if isinstance(e,list) and e[0]=='property']
        pnames={sval(p[1]) for p in props}
        out=['symbol',('S',name)]
        for e in parent[2:]:
            if isinstance(e,list) and e[0]=='property' and sval(e[1]) in pnames: continue
            if isinstance(e,list) and e[0]=='symbol':
                sub=list(e); sub[1]=('S', sval(e[1]).replace(sval(parent[1]),name,1)); out.append(sub)
            else: out.append(e)
        # insert props after name
        out=out[:2]+props+out[2:]
        return out
    return s
def pins(sym):
    """return list of dict(num,name,unit,x,y,angle,len,type)"""
    res=[]
    name=sval(sym[1])
    for e in sym[2:]:
        if isinstance(e,list) and e[0]=='symbol':
            m=re.match(r'.*_(\d+)_(\d+)$', sval(e[1])); unit=int(m.group(1))
            for p in e[2:]:
                if isinstance(p,list) and p[0]=='pin':
                    d={'type':p[1],'unit':unit}
                    for q in p[3:]:
                        if isinstance(q,list):
                            if q[0]=='at': d['x'],d['y']=float(q[1]),float(q[2]); d['angle']=float(q[3]) if len(q)>3 else 0
                            if q[0]=='length': d['len']=float(q[1])
                            if q[0]=='name': d['name']=sval(q[1])
                            if q[0]=='number': d['num']=sval(q[1])
                    res.append(d)
    return res
def prop(sym,k):
    for e in sym[2:]:
        if isinstance(e,list) and e[0]=='property' and sval(e[1])==k: return sval(e[2])
