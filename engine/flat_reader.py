"""Narrow flat Parquet reader for audited source files. Fails on unsupported encodings."""
import struct, io, ctypes, ctypes.util, numpy as np, pandas as pd
from thrift.protocol.TCompactProtocol import TCompactProtocol
from thrift.transport.TTransport import TMemoryBuffer
from thrift.Thrift import TType

def parse_struct(p):
 d={};p.readStructBegin()
 while True:
  _,typ,id=p.readFieldBegin()
  if typ==TType.STOP:break
  d[id]=parse(p,typ);p.readFieldEnd()
 p.readStructEnd();return d
def parse(p,t):
 if t==TType.BOOL:return p.readBool()
 if t==TType.BYTE:return p.readByte()
 if t==TType.I16:return p.readI16()
 if t==TType.I32:return p.readI32()
 if t==TType.I64:return p.readI64()
 if t==TType.DOUBLE:return p.readDouble()
 if t==TType.STRING:return p.readBinary()
 if t==TType.STRUCT:return parse_struct(p)
 if t in (TType.LIST,TType.SET):
  k,n=(p.readListBegin() if t==TType.LIST else p.readSetBegin());a=[parse(p,k) for _ in range(n)];(p.readListEnd() if t==TType.LIST else p.readSetEnd());return a
 if t==TType.MAP:
  k,v,n=p.readMapBegin();a={parse(p,k):parse(p,v) for _ in range(n)};p.readMapEnd();return a
 raise ValueError(t)
def header(b):
 tr=TMemoryBuffer(b);p=TCompactProtocol(tr);d=parse_struct(p);return d,tr._buffer.tell()
def metadata(b):
 assert b[:4]==b[-4:]==b'PAR1';n=struct.unpack_from('<I',b,len(b)-8)[0];return header(b[-8-n:-8])[0]
_z=ctypes.CDLL(ctypes.util.find_library('zstd'));_z.ZSTD_decompress.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.c_size_t];_z.ZSTD_decompress.restype=ctypes.c_size_t;_z.ZSTD_isError.argtypes=[ctypes.c_size_t];_z.ZSTD_isError.restype=ctypes.c_uint

def decompress(data,codec,n):
 if codec==0:assert len(data)==n;return data
 assert codec==6,codec
 dst=ctypes.create_string_buffer(n);v=_z.ZSTD_decompress(dst,n,data,len(data));assert not _z.ZSTD_isError(v) and v==n,(v,n);return dst.raw

def varint(b,pos):
 v=0;shift=0
 while True:
  x=b[pos];pos+=1;v|=(x&127)<<shift
  if x<128:return v,pos
  shift+=7

def hybrid(b,width,n):
 pos=0;a=[];size=(width+7)//8;mask=(1<<width)-1
 while len(a)<n:
  h,pos=varint(b,pos);assert h>0
  if h&1:
   k=(h>>1)*8;bl=(k*width+7)//8;bits=int.from_bytes(b[pos:pos+bl],'little');pos+=bl
   # prevent quadratic behavior for large packed runs
   if width:
    raw=np.frombuffer(b[pos-bl:pos],dtype=np.uint8);bit=np.unpackbits(raw,bitorder='little').reshape(-1,width);a.extend((bit.astype(np.uint64) @ (1<<np.arange(width,dtype=np.uint64))).tolist())
   else:a.extend([0]*k)
  else:
   k=h>>1;v=int.from_bytes(b[pos:pos+size],'little');pos+=size;a.extend([v]*k)
 assert len(a)>=n and pos<=len(b);return np.asarray(a[:n],dtype=np.int64)

def plain(b,t,n):
 if t in (1,2,4,5):
  typ={1:'<i4',2:'<i8',4:'<f4',5:'<f8'}[t];return np.frombuffer(b,dtype=typ,count=n).tolist()
 if t==0:return np.unpackbits(np.frombuffer(b,dtype=np.uint8),bitorder='little')[:n].astype(bool).tolist()
 if t==6:
  out=[];pos=0
  for i in range(n):
   k=struct.unpack_from('<I',b,pos)[0];pos+=4;out.append(b[pos:pos+k].decode('utf-8'));pos+=k
  assert pos==len(b),(pos,len(b));return out
 raise ValueError(('plain type',t))

def read(b):
 if not isinstance(b,bytes):b=open(b,'rb').read()
 m=metadata(b);schema=m[2][1:];assert all(x[3] in (0,1) and 5 not in x for x in schema);result={}
 for i,sc in enumerate(schema):
  name=sc[4].decode();arr=[];t=sc[1]
  for g in m[4]:
   c=g[1][i][3];assert c[3]==[sc[4]] and c[1]==t;pos=c.get(11,c[9]);count=0;dictionary=None;nulls=0
   while count<c[5]:
    ph,k=header(b[pos:]);pos+=k;data=decompress(b[pos:pos+ph[3]],c[4],ph[2]);pos+=ph[3]
    if ph[1]==2:
     assert ph[7][2]==0;dictionary=plain(data,t,ph[7][1]);continue
    assert ph[1]==0,ph;h=ph[5];n=h[1];enc=h[2];assert h[3]==3 and h[4]==3
    if sc[3]==1:
     k=struct.unpack_from('<I',data,0)[0];defs=hybrid(data[4:4+k],1,n);vals=data[4+k:]
    else:defs=np.ones(n,dtype=np.int64);vals=data
    vcount=int(defs.sum());nulls+=n-vcount
    if not vcount:values=[]
    elif enc==0:values=plain(vals,t,vcount)
    elif enc in (2,8):
     assert dictionary is not None;ix=hybrid(vals[1:],vals[0],vcount);values=[dictionary[j] for j in ix]
    else:raise ValueError(('encoding',enc))
    it=iter(values);arr.extend(next(it) if v else None for v in defs);count+=n
   assert count==g[3]==c[5];assert c.get(12,{}).get(3,nulls)==nulls,(name,nulls,c[12])
  assert len(arr)==m[3];result[name]=arr
 return pd.DataFrame(result)
