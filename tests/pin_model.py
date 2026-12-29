"""Every order of events when a capture hands over one pin. Hosts: 0 = running already (or absent),
1 = started by the capture. A host may be slow for ever, refuse, or die. python3 model.py [bug]"""
import sys
bug=sys.argv[1] if len(sys.argv)>1 else ""
# capture: phase, target; host: None absent, or [state, shown]; channel: sent, answer, open
start=[("try",0,(h0,False),("absent",False),(False,None,True),(False,None,True)) for h0 in("absent","idle","door")]
def steps(s):
    c,t,h0,h1,ch0,ch1=s; H=[h0,h1]; C=[ch0,ch1]
    def new(c=c,t=t,H=H,C=C): return (c,t,H[0],H[1],C[0],C[1])
    def put(l,i,v): l=list(l); l[i]=v; return l
    if c=="try":
        if H[0][0]=="idle": yield "send",new("wait",0,C=put(C,0,(True,None,True)))
        yield "start own host",new("wait",1,H=put(H,1,("idle",False)),C=put(C,1,(True,None,True)))
    if c=="wait":
        sent,ans,op=C[t]
        if ans: yield "read answer",new("ok" if ans=="Y" else "next",t)
        elif H[t][0]=="dead": yield "end of file",new("next",t)
        # giving up can come at any moment; shutdown and the last look are one step for the host
        if bug=="noshut": yield "give up",new("next",t)
        else: yield "give up",new("ok" if ans=="Y" else "next",t,C=put(C,t,(sent,ans,False)))
    if c=="next":
        if t==0: yield "own host",new("wait",1,H=put(H,1,("idle",False)),C=put(C,1,(True,None,True)))
        else: yield "save to a file",new("saved",t)
    if c in("try","wait","next"): yield "kill capture",new("killed",t,C=[(a,b,False) for a,b,_ in C])
    for i in(0,1):
        st,shown=H[i]; sent,ans,op=C[i]
        if st=="door": yield f"host{i} ends",new(H=put(H,i,("dead",shown)))
        if st=="idle" and sent and not ans:
            yield f"host{i} shows",new(H=put(H,i,("shown",True)))
            yield f"host{i} refuses",new(H=put(H,i,("done",False)),C=put(C,i,(sent,"N",op)))
        if st=="shown":
            if op: yield f"host{i} answers",new(H=put(H,i,("done",True)),C=put(C,i,(sent,"Y",op)))
            else: yield f"host{i} cannot answer",new(H=put(H,i,("done",bug=="keep")))
        if st in("idle","shown"): yield f"host{i} dies",new(H=put(H,i,("dead",False)))
seen={s:None for s in start}; todo=list(start); bad=None
while todo:
    s=todo.pop(); n=list(steps(s))
    for name,q in n:
        if q not in seen: seen[q]=(s,name); todo.append(q)
    pins=s[2][1]+s[3][1]
    if not n:
        c=s[0]
        # a host that died before answering is not counted; one that said yes keeps the pin
        if (c=="ok" and pins!=1) or (c=="saved" and pins!=0) or pins>1 or c not in("ok","saved","killed"): bad=bad or s
if bad:
    path=[]; q=bad
    while seen[q]: path.append(seen[q][1]); q=seen[q][0]
    print(len(seen),"states, WRONG:",bad[0],"pins",bad[2][1]+bad[3][1]," <- "," / ".join(reversed(path)))
else: print(len(seen),"states, always exactly one pin after exit 0 and none after a failure")
