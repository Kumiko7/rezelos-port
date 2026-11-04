import struct,sys,json
from unicorn import *
from unicorn.arm64_const import *
LIB,META,OUT=sys.argv[1:4]
d=open(LIB,'rb').read(); meta=open(META,'rb').read()
shoff,=struct.unpack_from('<Q',d,0x28); shnum,shstrndx=struct.unpack_from('<HH',d,0x3c)
secs=[struct.unpack_from('<IIQQQQIIQQ',d,shoff+i*64) for i in range(shnum)]
st=secs[shstrndx]; nm=lambda o:d[st[4]+o:d.index(b'\0',st[4]+o)].decode()
S={nm(s[0]):s for s in secs}
ds,dstr=S['.dynsym'],S['.dynstr']
syms=[]
for o in range(ds[4],ds[4]+ds[5],24):
    n,info,oth,shn,val,sz=struct.unpack_from('<IBBHQQ',d,o)
    syms.append((d[dstr[4]+n:d.index(b'\0',dstr[4]+n)].decode(),shn,val))
mu=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
mu.mem_map(0,0x3200000)
mu.mem_write(0,d[:0x2a17f30]); mu.mem_write(0x2a192a0,d[0x2a182a0:0x2a182a0+0x51a530])
mu.reg_write(UC_ARM64_REG_CPACR_EL1,0x300000)
STK=0x10000000; mu.mem_map(STK,0x400000)
TLS=0x18000000; mu.mem_map(TLS,0x10000); mu.reg_write(UC_ARM64_REG_TPIDR_EL0,TLS+0x1000)
HEAP=0x40000000; HSZ=0x20000000; mu.mem_map(HEAP,HSZ); hp=[HEAP]; sizes={}
STUB=0x3300000; mu.mem_map(STUB,0x100000)
stubs={}; stubaddr={}
def stub_for(name):
    if name not in stubaddr:
        a=STUB+len(stubaddr)*4; stubaddr[name]=a; stubs[a]=name; mu.mem_write(a,struct.pack('<I',0xd65f03c0))  # ret
    return stubaddr[name]
# relocations
for sec in ('.rela.dyn','.rela.plt'):
    r=S[sec]
    for o in range(r[4],r[4]+r[5],24):
        off,info,add=struct.unpack_from('<QQq',d,o); t=info&0xffffffff; si=info>>32
        if t==1027: v=add
        elif t in (257,1025,1026):
            name,shn,val=syms[si]; v=(val if shn else stub_for(name))+(add if t==257 else 0)
        else: continue
        mu.mem_write(off,struct.pack('<Q',v&0xffffffffffffffff))
def malloc(n):
    n=(n+15)&~15 or 16; a=hp[0]; hp[0]+=n+16; sizes[a]=n; return a
R=lambda i:mu.reg_read(UC_ARM64_REG_X0+i)
def cstr(a):
    b=b''
    while True:
        c=bytes(mu.mem_read(a,256)); i=c.find(b'\0')
        if i>=0: return b+c[:i]
        b+=c; a+=256
unknown=set()
def hook(mu,addr,size,u):
    name=stubs.get(addr)
    if name is None: return
    r=0
    if name in('malloc',): r=malloc(R(0))
    elif name=='calloc': r=malloc(R(0)*R(1))
    elif name=='realloc':
        r=malloc(R(1)); 
        if R(0): mu.mem_write(r,bytes(mu.mem_read(R(0),min(sizes.get(R(0),R(1)),R(1)))))
    elif name=='posix_memalign': p=malloc(R(2)+R(1)); p=(p+R(1)-1)&~(R(1)-1); mu.mem_write(R(0),struct.pack('<Q',p)); r=0
    elif name in('memcpy','memmove'): 
        if R(2): mu.mem_write(R(0),bytes(mu.mem_read(R(1),R(2))))
        r=R(0)
    elif name=='memset':
        if R(2): mu.mem_write(R(0),bytes([R(1)&0xff])*R(2))
        r=R(0)
    elif name=='memcmp':
        a=bytes(mu.mem_read(R(0),R(2)));b=bytes(mu.mem_read(R(1),R(2))); r=0 if a==b else (1 if a>b else -1)&0xffffffffffffffff
    elif name=='strlen': r=len(cstr(R(0)))
    elif name in('free','pthread_mutex_lock','pthread_mutex_unlock','pthread_mutex_init','pthread_mutex_destroy','__android_log_print','pthread_once','pthread_cond_broadcast'): r=0
    elif name=='__stack_chk_fail': print('stack chk fail'); mu.emu_stop()
    elif name=='abort': print('abort @',hex(mu.reg_read(UC_ARM64_REG_LR))); mu.emu_stop()
    else:
        if name not in unknown: print('unhandled',name,'lr',hex(mu.reg_read(UC_ARM64_REG_LR)))
        unknown.add(name)
    mu.reg_write(UC_ARM64_REG_X0,r&0xffffffffffffffff)
mu.hook_add(UC_HOOK_CODE,hook,begin=STUB,end=STUB+0x100000)
def bad(mu,acc,addr,size,val,u):
    print('BAD mem',acc,hex(addr),'pc',hex(mu.reg_read(UC_ARM64_REG_PC))); return False
mu.hook_add(UC_HOOK_MEM_UNMAPPED,bad)
buf=malloc(len(meta)); mu.mem_write(buf,meta)
RET=STUB+0xff000; mu.mem_write(RET,struct.pack('<I',0xd503201f))
mu.reg_write(UC_ARM64_REG_SP,STK+0x3f0000); mu.reg_write(UC_ARM64_REG_LR,RET)
mu.reg_write(UC_ARM64_REG_X0,buf); mu.reg_write(UC_ARM64_REG_X1,len(meta))
import time;t=time.time()
try: mu.emu_start(int(sys.argv[4],16) if len(sys.argv)>4 else 0xda4884,RET)
except UcError as e: print('UcError',e,'pc',hex(mu.reg_read(UC_ARM64_REG_PC)))
x0=mu.reg_read(UC_ARM64_REG_X0); print('ret x0',hex(x0),'time',round(time.time()-t,1))
for cand in (x0,buf):
    try:
        h=bytes(mu.mem_read(cand,16)); print(hex(cand),h.hex())
        if h[:4]==b'\xaf\x1b\xb1\xfa': open(OUT,'wb').write(bytes(mu.mem_read(cand,len(meta)))); print('WROTE',OUT)
    except UcError: pass
blob=bytes(mu.mem_read(x0,len(meta)+0x10000)); open(OUT+'.raw','wb').write(blob)
