"""Reconstruct HOC pre-R10 and form-relaxed evidence for approved E5 v5.

The restricted CASE evaluator below is reused from the archived, verified
Step 2 research. The frozen original HOC CASE is extracted from Code8;
only the column aliases and grouped nonzero indicators are translated.
"""
import re
import pandas as pd
TOKEN=re.compile(r"\s*(?:('(?:''|[^'])*')|([A-Za-z_][A-Za-z_0-9.]*)|(\d+(?:\.\d+)?)|(<>|<=|>=|[(),+=<>-]))")
class Parser:
    def __init__(self,s):
        self.t=[]; p=0
        while p<len(s):
            if not s[p:].strip(): break
            m=TOKEN.match(s,p)
            if not m: raise ValueError(s[p:p+80])
            if m[1]: self.t.append(('str',m[1][1:-1].replace("''","'")))
            elif m[2]: self.t.append(('id',m[2].lower()))
            elif m[3]: self.t.append(('num',float(m[3])))
            else: self.t.append(('op',m[4]))
            p=m.end()
        self.i=0
    def peek(self,x): return self.i<len(self.t) and self.t[self.i][1]==x
    def take(self,x=None):
        t=self.t[self.i]; self.i+=1
        if x is not None: assert t[1]==x,(t,x)
        return t
    def atom(self):
        if self.peek('+'): self.take(); return self.atom()
        if self.peek('('):
            self.take(); a=self.or_(); self.take(')'); return a
        t=self.take()
        if t[0] in ['str','num']: return ('const',t[1])
        if self.peek('('):
            self.take(); args=[self.or_()]
            while self.peek(','): self.take(); args.append(self.or_())
            self.take(')'); return ('call',t[1],tuple(args))
        return ('col',t[1])
    def add(self):
        a=self.atom()
        while self.peek('+'): self.take(); a=('+',a,self.atom())
        return a
    def cmp(self):
        a=self.add()
        if self.peek('is'):
            self.take(); self.take('null'); return ('isnull',a)
        negate=False
        if self.peek('not'): self.take(); negate=True
        if self.peek('in'):
            self.take(); self.take('('); args=[self.add()]
            while self.peek(','): self.take(); args.append(self.add())
            self.take(')'); return ('notin' if negate else 'in',a,tuple(args))
        if self.i<len(self.t) and self.t[self.i][1] in ['>','<','=','<>','>=','<=']:
            op=self.take()[1]; return (op,a,self.add())
        return a
    def and_(self):
        a=self.cmp()
        while self.peek('and'): self.take(); a=('and',a,self.cmp())
        return a
    def or_(self):
        a=self.and_()
        while self.peek('or'): self.take(); a=('or',a,self.and_())
        return a
    def parse(self):
        a=self.or_(); assert self.i==len(self.t),self.t[self.i:]; return a
class Evaluator:
    def __init__(self,df): self.df=df; self.cache={}
    def run(self,node):
        if node in self.cache: return self.cache[node]
        op=node[0]
        if op=='const': out=node[1]
        elif op=='col': out=self.df[node[1]]
        elif op=='call':
            name=node[1]; args=[self.run(a) for a in node[2]]
            if name=='upper': out=args[0].str.upper()
            elif name=='replace': out=args[0].str.replace(args[1],args[2],regex=False)
            elif name=='nvl': out=args[0].fillna(args[1])
            elif name=='abs': out=args[0].abs()
            elif name in ['instr','regexp_instr']:
                assert not args[2:] or all(a==1 for a in args[2:])
                out=args[0].str.contains(args[1],regex=name=='regexp_instr',na=False).astype('float64').mask(args[0].isna())
            else: raise ValueError(name)
        elif op=='isnull': out=pd.isna(self.run(node[1]))
        elif op in ['in','notin']:
            a=self.run(node[1]); out=a.isin([self.run(x) for x in node[2]])
            if op=='notin': out=~out & a.notna()
        else:
            a=self.run(node[1]); b=self.run(node[2])
            if op=='+': out=a+b
            elif op=='and': out=a & b
            elif op=='or': out=a | b
            else:
                out={'=':lambda:a==b,'<>':lambda:a!=b,'>':lambda:a>b,'<':lambda:a<b,'>=':lambda:a>=b,'<=':lambda:a<=b}[op]()
                out=out & pd.notna(a) & pd.notna(b)
        self.cache[node]=out; return out
    def case(self,sql):
        branches=re.findall(r"\bwhen\s+(.*?)\s+then\s+'([^']+)'",sql,flags=re.S|re.I)
        out=pd.Series('Other',index=self.df.index); used=pd.Series(False,index=self.df.index)
        for expr,label in branches:
            hit=self.run(Parser(expr).parse()).fillna(False)&~used
            out.loc[hit]=label; used|=hit
        return out


# Code8 original HOC CASE, before R10. Do not replace with a new taxonomy.
_HOC_ORIGINAL = r"""case 
       
        when cause_of_loss = 'Earthquake' then 'EQ'        
        when coverage = 'Bldg Ord' then 'ord law'
        when coverage in ('Cal Pak','2nd Cal Pak')  then 'cal pak'   
       
        when coverage_type = 'F. Medical Payments' then 'MEDPAY'
       
       
       
       
        when coverage_type = 'Coverage F - Medical Payments To Others' then 'MEDPAY'
        when cause_group = '3rd Party Casualty' then 'Liability'
          when regexp_instr(upper(claim_desc), '(^|[^A-Z])LIGHTEN' , 1, 1) + regexp_instr(upper(claim_desc), '(^|[^A-Z])LIGHTN' , 1, 1) + instr(upper(claim_desc), 'THUNDER, LIGHTING,', 1, 1)  
          + regexp_instr(upper(claim_desc), '(^|[^A-Z])HAIL' , 1, 1) + regexp_instr(upper(claim_desc), '(^|[^A-Z])HALE' , 1, 1) > 0
                and regexp_instr(upper(claim_desc), '(^|[^A-Z])RAIN', 1, 1) + regexp_instr(upper(claim_desc), '(^|[^A-Z])WATER', 1, 1) +
                regexp_instr(upper(claim_desc), '(^|[^A-Z])WTR' , 1, 1) < 1
                and (form_n is null or form_n not in (4,6))
         and  abs(loss_nz) + abs(alloc_nz) + abs(unalloc_nz) <> 0
                then 'Non-Water Storm'
          when ((nvl(backup,0)> 0) 
              or (regexp_instr(upper(claim_desc), '(^|[^A-Z])BACKUP', 1, 1)
               + regexp_instr(upper(claim_desc), '(^|[^A-Z])BACK UP', 1, 1)
               + regexp_instr(upper(claim_desc), '(^|[^A-Z])BACKING UP', 1, 1)
               + regexp_instr(upper(claim_desc), '(^|[^A-Z])BACKED UP', 1, 1)
               + regexp_instr(upper(claim_desc), '(^|[^A-Z])BACK-UP', 1, 1)
               + regexp_instr(upper(claim_desc), '(^|[^A-Z])OVERFLOW', 1, 1)
               + regexp_instr(upper(claim_desc), '(^|[^A-Z])OVER FLOW', 1, 1)
               + regexp_instr(upper(claim_desc), '(^|[^A-Z])CLOGGED', 1, 1)
               + regexp_instr(upper(claim_desc), '(^|[^A-Z])BLOCKAGE', 1, 1) > 0
               and regexp_instr(upper(claim_desc), '(^|[^A-Z])ROOF', 1, 1)
               + instr(upper(claim_desc), 'A/C', 1, 1)
               + instr(upper(claim_desc), 'AIR CONDITION' , 1, 1)
               + regexp_instr(upper(claim_desc), '(^|[^A-Z])AC([^A-Z]|$)' , 1, 1)
               + regexp_instr(upper(claim_desc), '(^|[^A-Z])FRIDGE' , 1, 1)
               + regexp_instr(upper(claim_desc), '(^|[^A-Z])FRIGE' , 1, 1)
               = 0))
               and (water_flag > 0 or (structure_flag>0 and (regexp_instr(replace(upper(claim_desc), 'NO WATER DAMAGE','xxx'),'(^|[^A-Z])WATER', 1, 1) +
          regexp_instr(replace(upper(claim_desc), 'NO WTR DAMAGE','xxx'),'(^|[^A-Z])WTR', 1, 1)
          +regexp_instr(replace(upper(claim_desc),'GAS LEAK','xxx'), '(^|[^A-Z])LEAK', 1, 1)>0)))
         and  abs(loss_nz) + abs(alloc_nz) + abs(unalloc_nz) <> 0
               and (form_n is null or form_n <> 4)
               then 'Backup'
          when breakdown_flag
              + instr(upper(claim_desc), 'WATER HEAT' , 1, 1)
              + instr(upper(claim_desc), 'DISHWA' , 1, 1)
              + instr(upper(claim_desc), 'DISH WASHER' , 1, 1)
              + instr(upper(claim_desc), 'WASHING MACHINE' , 1, 1)
              + instr(upper(claim_desc), 'MALFUN' , 1, 1)
              
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])BREAKDOWN' , 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])AIR CONDITION' , 1, 1)
              
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])FRIDGE' , 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])FRIGE' , 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])SUMP PUMP', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])SHORTED', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])COMPRESSOR', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])FREEZER BROKE DOWN', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])REFRIG BROKE DOWN', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])REFRIGERATOR BROKE DOWN', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])APPLIANCE', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])BROKE', 1, 1)
              + nvl(breakdown,0) > 0
                and regexp_instr(upper(claim_desc), '(^|[^A-Z])PIPE' , 1, 1) 
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])LINE' , 1, 1)
                + instr(upper(claim_desc), 'BACKED UP' , 1, 1)
                +regexp_instr(upper(claim_desc), '(^|[^A-Z])OVERFLOW' , 1, 1)
                +regexp_instr(upper(claim_desc), '(^|[^A-Z])WATER' , 1, 1)
                +regexp_instr(upper(claim_desc), '(^|[^A-Z])WTR' , 1, 1)
                +regexp_instr(upper(claim_desc), '(^|[^A-Z])LEAK' , 1, 1)
                +regexp_instr(upper(claim_desc), '(^|[^A-Z])HOSE' , 1, 1)
                +regexp_instr(upper(claim_desc), '(^|[^A-Z])BURST' , 1, 1)
                +regexp_instr(upper(claim_desc), '(^|[^A-Z])FLOOD' , 1, 1)
                = 0
                and theftvand_flag = 0 and FIRE_FLAG=0
                and (form_n is null or form_n <> 4)
         and  abs(loss_nz) + abs(alloc_nz) + abs(unalloc_nz) <> 0
                then 'Breakdown'
          when ((storm_flag > 0
                  and regexp_instr(upper(claim_desc), '(^|[^A-Z])RAIN', 1, 1)
                  +regexp_instr(upper(claim_desc), '(^|[^A-Z])WATER', 1, 1)
                  +regexp_instr(upper(claim_desc), '(^|[^A-Z])WTR', 1, 1)
                  + instr(upper(claim_desc), 'FLOOD', 1, 1)
                  + instr(upper(claim_desc), 'FROZE', 1, 1)
                  + regexp_instr(upper(claim_desc), '(^|[^A-Z])ICE ', 1, 1) >0)
                or regexp_instr(upper(claim_desc), '(^|[^A-Z])SNOW', 1, 1)
                  + regexp_instr(upper(claim_desc), '(^|[^A-Z])ICE DAMAGE')> 0
                and (water_flag > 0 or (structure_flag>0 and (regexp_instr(replace(upper(claim_desc), 'NO WATER DAMAGE','xxx'),'(^|[^A-Z])WATER', 1, 1) +
          regexp_instr(replace(upper(claim_desc), 'NO WTR DAMAGE','xxx'),'(^|[^A-Z])WTR', 1, 1)
          +regexp_instr(replace(upper(claim_desc),'GAS LEAK','xxx'), '(^|[^A-Z])LEAK', 1, 1)>0)))
                )
                and (form_n is null or form_n not in (4,6))
         and  abs(loss_nz) + abs(alloc_nz) + abs(unalloc_nz) <> 0
                then 'Water Weather'
          when (regexp_instr(replace(upper(claim_desc),'GAS LEAK','xxx'), '(^|[^A-Z])LEAK', 1, 1) = 0 and regexp_instr(upper(claim_desc), '(^|[^A-Z])WATER' , 1, 1) = 0
                and (regexp_instr(replace(upper(claim_desc), 'WINDOW', 'xxx'), '(^|[^A-Z])WIND', 1, 1) 
                +instr(upper(claim_desc), 'STORM' , 1, 1)  > 0))
                or instr(upper(claim_desc), 'TORNADO', 1, 1) >0 
                or ((regexp_instr(replace(upper(claim_desc),'BLEW UP','xxx'),'(^|[^A-Z])BLEW' , 1, 1) + 
                 regexp_instr(replace(upper(claim_desc),'BLOW UP','xxx'),'(^|[^A-Z])BLOW' , 1, 1) + 
                 regexp_instr(upper(claim_desc), '(^|[^A-Z])FLEW' , 1, 1) + 
                 regexp_instr(upper(claim_desc), '(^|[^A-Z])BLOWN' , 1, 1) + 
                 regexp_instr(upper(claim_desc), '(^|[^A-Z])BLOW DOWN' , 1, 1) + 
                 
                 regexp_instr(upper(claim_desc), '(^|[^A-Z])ROOF' , 1, 1) + 
                 instr(upper(claim_desc), 'TREE' , 1, 1) +
                 instr(upper(claim_desc), 'HURRICANE' , 1, 1) +
                 instr(upper(claim_desc), 'BLIZZARD' , 1, 1) +
                 regexp_instr(upper(claim_desc), '(^|[^A-Z])HAIL' , 1, 1) +
                 instr(upper(claim_desc), 'WEIGHT OF SNOW' , 1, 1) > 0 )
                  and storm_flag > 0) 
                or ((
                 regexp_instr(replace(upper(claim_desc),'BLEW UP','xxx'),'(^|[^A-Z])BLEW' , 1, 1) + regexp_instr(replace(upper(claim_desc),'BLOW UP','xxx'),'(^|[^A-Z])BLOW' , 1, 1) + instr(upper(claim_desc), 'FLEW' , 1, 1) + instr(upper(claim_desc), 'BLOWN' , 1, 1) + instr(upper(claim_desc), 'BLOW DOWN' , 1, 1) + regexp_instr(upper(claim_desc), '(^|[^A-Z])ROOF' , 1, 1) + instr(upper(claim_desc), 'TREE' , 1, 1) +instr(upper(claim_desc), 'HURRICANE' , 1, 1) +instr(upper(claim_desc), 'BLIZZARD' , 1, 1) +regexp_instr(upper(claim_desc), '(^|[^A-Z])HAIL' , 1, 1) +instr(upper(claim_desc), 'WEIGHT OF SNOW' , 1, 1) > 0 )and instr(upper(claim_desc), 'STORM' , 1, 1) > 0) 
                and (form_n is null or form_n not in (4,6))
         and  abs(loss_nz) + abs(alloc_nz) + abs(unalloc_nz) <> 0
         and FIRE_FLAG=0
                then 'Non-Water Storm'
          when liability_flag
               + instr(upper(claim_desc), 'LANDLORD HARASS', 1, 1) > 0 
                    and instr(replace(replace(replace(replace(replace(replace(upper(claim_desc),'FIRE HYDRANT', 'xxx'), 'FIRE HAZARD', 'xxx'), 
                    'FIREARM', 'xxx'), 'FIRE PLACE', 'xxx'),'FIREPLACE', 'xxx'), '** NOT A FIRE LOSS **', 'xxx'), 'FIRE', 1, 1) <1 
         and  abs(loss_nz) + abs(alloc_nz) + abs(unalloc_nz) <> 0
                and fire_flag=0
                then 'Liability'
          when regexp_instr(replace(upper(claim_desc),'GAS LEAK','xxx'), '(^|[^A-Z])LEAK', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])BURST', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])BROKE', 1, 1)
              + instr(upper(claim_desc), 'BREAK', 1, 1)
              + instr(upper(claim_desc), 'RUPTURED', 1, 1)
              + instr(upper(claim_desc), 'SPRINKLER BROKE', 1, 1)
              + instr(upper(claim_desc), 'SPRINKLERS BROKE', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])BREAK', 1, 1)> 0
                and (water_flag > 0 or (structure_flag>0 and (regexp_instr(replace(upper(claim_desc), 'NO WATER DAMAGE','xxx'),'(^|[^A-Z])WATER', 1, 1) +
          regexp_instr(replace(upper(claim_desc), 'NO WTR DAMAGE','xxx'),'(^|[^A-Z])WTR', 1, 1)
          +regexp_instr(replace(upper(claim_desc),'GAS LEAK','xxx'), '(^|[^A-Z])LEAK', 1, 1)
          +regexp_instr(upper(claim_desc), '(^|[^A-Z])PIPE', 1, 1)>0)))
                
         and  abs(loss_nz) + abs(alloc_nz) + abs(unalloc_nz) <> 0
                then 'Leak/Burst'
          when ((water_flag > 0 or (structure_flag>0 and (regexp_instr(replace(upper(claim_desc), 'NO WATER DAMAGE','xxx'),'(^|[^A-Z])WATER', 1, 1) +
          regexp_instr(replace(upper(claim_desc), 'NO WTR DAMAGE','xxx'),'(^|[^A-Z])WTR', 1, 1)
          +regexp_instr(replace(upper(claim_desc),'GAS LEAK','xxx'), '(^|[^A-Z])LEAK', 1, 1)>0))) or
              + instr(upper(claim_desc), 'MOISTURE', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])MOLD', 1, 1) > 0 )
                and (form_n is null or form_n <> 4)
         and abs(loss_nz) + abs(alloc_nz) + abs(unalloc_nz) <> 0
                then 'Water NW'
          when (coverage_type = 'Identity Fraud' or
               theftvand_flag 
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])TENANT MOVED OUT', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])THEFT', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])TENANTS MOVED OUT', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])TENANT SKIPPED OUT', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])TENANTS CAUSED DAMAGE', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])TENANT DESTROY', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])TENANTS DESTROY', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])TENANT BROKE', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])EVICT', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])TENANTS REMOVED', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])TENANT CAUSED DAMAGE', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])TENANTS DAMAGE', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])TENANT DAMAGE', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])BROKEN INTO', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])TENANTS RUIN', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])TENANT CUT', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])VANDALISM', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])VANDALIZED', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])MARIJUANA', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])UNKNOWN PERSON', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])UNKNOWN INDIVIDUAL', 1, 1)
                + instr(replace(upper(claim_desc),'PIPE BROKE IN','xxx'), 'BROKE IN', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])HEARING AID', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])SCHED', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])SKUNK', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])MOTORIST', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])HIT AND RUN', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])VEHICLE', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])POLICE', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])NECKLACE', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])MISSING', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])CAMERA', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])BROKEN INTO', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])BURGLAR', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])STOLE', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])SUSPECT BROKE', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])SOMEBODY HIT', 1, 1)
                
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])GOLD', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])VEH ROLLED', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])ANIMAL', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])OPOSSUM', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])DEER', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])RODENT', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])BATS', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])BEEHIVE', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])METH LAB', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])RUN OVER', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])VANDAL', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])EARRING', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])RING', 1, 1) 
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])JEWELRY', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])WATCH', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])LOST', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])EGG', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])BASEBALL', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])BB GUN', 1, 1) 
                
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])GRAFFITI', 1, 1)
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])STOLE', 1, 1)> 0)
         and  abs(loss_nz) + abs(alloc_nz) + abs(unalloc_nz) <> 0 
               and FIRE_FLAG=0
                then 'Theft/Vandalism'
           when fire_flag + instr(replace(replace(replace(replace(replace(replace(replace(replace(upper(claim_desc),'FIRE SPRINKLER', 'xxx'),'FIRE LINE', 'xxx'),'FIRE HYDRANT', 'xxx'), 'FIRE HAZARD', 'xxx'), 'FIREARM', 'xxx'), 'FIRE PLACE', 'xxx'),'FIREPLACE', 'xxx'), '** NOT A FIRE LOSS **', 'xxx'), 'FIRE', 1, 1) 
               + regexp_instr(upper(claim_desc), '(^|[^A-Z])BURNED', 1, 1)
               + regexp_instr(upper(claim_desc), '(^|[^A-Z])BURNING', 1, 1)
               + regexp_instr(upper(claim_desc), '(^|[^A-Z])SMOKE', 1, 1) > 0
                and (form_n is null or form_n <> 4) 
         and  abs(loss_nz) + abs(alloc_nz) + abs(unalloc_nz) <> 0
                then 'Fire'
          when storm_flag
                + regexp_instr(upper(claim_desc), '(^|[^A-Z])STORM', 1, 1) > 0
               and (form_n is null or form_n not in (4,6)) and FIRE_FLAG = 0
         and  abs(loss_nz) + abs(alloc_nz) + abs(unalloc_nz) <> 0
               then 'Non-Water Storm'
          when (breakdown_flag
              + instr(upper(claim_desc), 'WATER HEAT' , 1, 1)
              + instr(upper(claim_desc), 'DISHWA' , 1, 1)
              + instr(upper(claim_desc), 'DISH WASHER' , 1, 1)
              + instr(upper(claim_desc), 'WASHING MACHINE' , 1, 1)
              + instr(upper(claim_desc), 'MALFUN' , 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])A/C' , 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])BREAKDOWN' , 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])AIR CONDITION' , 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])AC([^A-Z]|$)' , 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])FRIDGE' , 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])FRIGE' , 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])SUMP PUMP', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])SHORTED', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])COMPRESSOR', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])FREEZER BROKE DOWN', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])REFRIG BROKE DOWN', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])REFRIGERATOR BROKE DOWN', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])APPLIANCE', 1, 1)
              + regexp_instr(upper(claim_desc), '(^|[^A-Z])BROKE', 1, 1)
              + nvl(breakdown,0)
               > 0
                or (regexp_instr(upper(claim_desc), '(^|[^A-Z])SURGE', 1, 1)
                 + regexp_instr(upper(claim_desc), '(^|[^A-Z])OUTAGE', 1, 1)
                 + regexp_instr(upper(claim_desc), '(^|[^A-Z])WIRING', 1, 1)
                 + regexp_instr(upper(claim_desc), '(^|[^A-Z])CIRCUIT', 1, 1)>0))and theftvand_flag = 0 and FIRE_FLAG=0 and FIRE_FLAG=0
               and (form_n is null or form_n <> 4)
         and  abs(loss_nz) + abs(alloc_nz) + abs(unalloc_nz) <> 0
               then 'Breakdown'
          else 'Other' end"""


def _correct_parentheses(case):
    start = case.index("when (regexp_instr(replace(upper(claim_desc),'GAS LEAK','xxx')")
    end = case.index("then 'Non-Water Storm'", start)
    cond = case[start + 4:end]
    cut = cond.index('and (form_n is null or form_n not in (4,6))')
    return case[:start] + 'when (' + cond[:cut] + ') ' + cond[cut:] + case[end:]


_HOC_CORRECTED = _correct_parentheses(_HOC_ORIGINAL)
_HOC_UNDERLYING, _removed = re.subn(
    r'\band\s*\(form_n is null or form_n (?:not in \(4,6\)|<> 4)\)',
    '', _HOC_CORRECTED, flags=re.I,
)
assert _removed == 9


def replay_hoc(rows):
    """Return original and form-relaxed HOC labels, indexed by row.

    Batches bound memory from the evaluator's cached vector expressions.
    DFC has no R10 or form-guard overlay and does not use this replay.
    """
    result = []
    for start in range(0, len(rows), 20000):
        ev = Evaluator(rows.iloc[start:start + 20000])
        original = ev.case(_HOC_ORIGINAL)
        underlying = ev.case(_HOC_UNDERLYING)
        result.append(pd.DataFrame({
            'original': original, 'underlying': underlying,
        }))
    return pd.concat(result) if result else pd.DataFrame(
        index=rows.index, columns=['original', 'underlying']
    )
