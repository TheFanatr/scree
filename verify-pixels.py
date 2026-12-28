import json,struct,zlib,pathlib
def png(path):
 raw=path.read_bytes();assert raw[:8]==b'\x89PNG\r\n\x1a\n';offset=8;parts=[]
 while offset<len(raw):
  n=struct.unpack('>I',raw[offset:offset+4])[0];typ=raw[offset+4:offset+8];payload=raw[offset+8:offset+8+n];offset+=12+n
  if typ==b'IHDR':w,h,bit,kind,comp,flt,interlace=struct.unpack('>IIBBBBB',payload)
  elif typ==b'IDAT':parts.append(payload)
  elif typ==b'IEND':break
 assert bit==8 and kind in (2,6) and interlace==0,(bit,kind,interlace)
 channels=3 if kind==2 else 4;stride=w*channels;data=zlib.decompress(b''.join(parts));prev=bytearray(stride);rows=[];off=0
 def paeth(a,b,c):
  p=a+b-c;da,db,dc=abs(p-a),abs(p-b),abs(p-c)
  return a if da<=db and da<=dc else b if db<=dc else c
 for _ in range(h):
  f=data[off];row=bytearray(data[off+1:off+stride+1]);off+=stride+1
  for i in range(stride):
   a=row[i-channels] if i>=channels else 0;b=prev[i];c=prev[i-channels] if i>=channels else 0
   row[i]=(row[i]+(0 if f==0 else a if f==1 else b if f==2 else (a+b)//2 if f==3 else paeth(a,b,c)))&255
  rows.append(row);prev=row
 def at(x,y):
  assert 0<=x<w and 0<=y<h
  return tuple(rows[y][x*channels:x*channels+3])
 return w,h,at
j=json.load(open('browser-result.json'));out=[]
for case in j['sizes']:
 width=case['width'];g=case['geom']
 assert len(case['shots'])==2
 for shot in case['shots']:
  w,h,at=png(pathlib.Path(shot['name']))
  def sample(x,y):
   return at(round(g['left']+x*g['width']/760),round(g['top']+y*g['height']/430))
  target=sample(40,40);marker=sample(710,385);heart=sample(735,420)
  assert target==(37,79,119),(width,target)
  assert marker==(251,235,145),(width,marker)
  expected=tuple(bytes.fromhex(shot['fill'][1:]))
  assert heart==expected,(width,heart,expected)
  out.append(dict(width=width,frame=shot['frame'],target=target,marker=marker,heartbeat_pixel=heart))
print(json.dumps({'pass':True,'screenshots':out},indent=2))
