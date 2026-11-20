"""Refresh public room state from kostjc without exporting customer records."""
import datetime,hashlib,importlib.util,json,os,re,sqlite3,subprocess,sys,zlib
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def command(args,**kw):return subprocess.run(args,cwd=ROOT,check=True,capture_output=True,text=True,**kw)
def repository():
 branch=command(['git','symbolic-ref','--short','HEAD']).stdout.strip()
 remote=command(['git','config',f'branch.{branch}.remote']).stdout.strip()
 url=command(['git','remote','get-url',remote]).stdout.strip()
 assert re.fullmatch(r'(git@github\.com:|https://github\.com/)kokizzu/benalu\.dev(?:\.git)?',url),'Unexpected repository'
 refs=command(['git','ls-remote','--symref',remote,'HEAD'],timeout=45).stdout
 primary=re.search(r'^ref: refs/heads/(\S+)\s+HEAD$',refs,re.M).group(1)
 assert branch==primary,'Work must stay on the verified primary branch'
 return remote,branch
def inspect():
 remote,branch=repository();command(['git','fetch','--no-tags',remote,branch],timeout=60)
 print('REPOSITORY kokizzu/benalu.dev PRIMARY',branch)
 print('AHEAD_BEHIND',command(['git','rev-list','--left-right','--count','HEAD...'+remote+'/'+branch]).stdout.strip())
 print('WORKTREE\n'+command(['git','status','--short']).stdout)
 print('STAGED\n'+command(['git','diff','--cached','--name-only']).stdout)
 print('UPSTREAM_FILES',command(['git','ls-tree','--name-only',remote+'/'+branch]).stdout)

def storage():
 path=ROOT/'.codex';path.mkdir(exist_ok=True,mode=0o700)
 c=sqlite3.connect(path/'room-state.sqlite3');c.execute('CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY,data BLOB)');return c
def save(c,key,data):c.execute('INSERT OR REPLACE INTO state VALUES(?,?)',(key,zlib.compress(json.dumps(data,ensure_ascii=False).encode(),9)));c.commit()
def load(c,key):
 row=c.execute('SELECT data FROM state WHERE key=?',(key,)).fetchone();assert row,'Plan this room update first';return json.loads(zlib.decompress(row[0]))
def sha(text):return hashlib.sha256(text.encode()).hexdigest()
def live_rooms():
 kost=ROOT.parent/'kostjc';spec=importlib.util.spec_from_file_location('kostjc_backup',kost/'scripts/server-backup.py');helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
 remote=(kost/'scripts/server-backup-remote.py').read_text().split("if __name__=='__main__':",1)[0]
 sql='''SELECT r."roomName",r."basePriceIDR",r."roomSize",r."imageUrl",COALESCE(MAX(CASE WHEN b."deletedAt"=0 THEN b."dateEnd" END),'') FROM "rooms" r LEFT JOIN "bookings" b ON b."roomId"=r."id" WHERE r."deletedAt"=0 GROUP BY r."id" ORDER BY r."roomName" ASC'''
 code="local r,err=box.execute([=["+sql+"]=]);assert(r,tostring(err));return r.rows"
 payload=remote+'\nprint(json.dumps(tt_query('+json.dumps(code)+')))\n'
 result=command(helper.ssh()+['python3','-'],input=payload,timeout=90)
 return json.loads(result.stdout)
def parse_rooms(text):
 code="const fs=require('fs');const text=fs.readFileSync(0,'utf8');import('data:text/javascript;base64,'+Buffer.from(text).toString('base64')).then(m=>console.log(JSON.stringify(m)));"
 return json.loads(command(['node','-e',code],input=text).stdout)
def public_rows(rows,today):
 result={}
 for name,price,size,image,available in rows:
  name=str(name).strip().upper();assert re.fullmatch('[A-J][0-9][A-Z0-9]*',name),'Room outside the rendered buildings: '+name
  assert name not in result,'Duplicate room name: '+name
  assert isinstance(price,int) and price>=0,'Invalid room price: '+name
  if price==0:continue
  # Legacy production room prices are stored in thousands of rupiah.
  if price<10000:price*=1000
  available=str(available or '').strip() or today;datetime.date.fromisoformat(available)
  size=str(size or '').strip() or '3x4'
  assert re.fullmatch(r'\d+(?:\.\d+)?\s*x\s*\d+(?:\.\d+)?',size),'Invalid room size: '+name
  result[name]=dict(name=name,normalPrice=price,size=size,availableAt=available,image_url=image or '/placeholder-image.webp',facilities=[])
 assert result,'Refusing an empty room listing'
 return result
def update_property(block,key,value):
 pattern=re.compile(r'(?m)^([ \t]*'+re.escape(key)+r':[ \t]*)(.*)(,[ \t]*(?://.*)?$)')
 literal=format(value,',').replace(',','_') if isinstance(value,int) else json.dumps(value,ensure_ascii=False)
 block,count=pattern.subn(lambda m:m[1]+literal+m[3],block);assert count==1,'Expected one '+key+' field'
 return block
def new_room(room):
 lines=['  {']
 for key in ['name','image_url','size','availableAt','normalPrice','facilities']:
  value=room[key];literal=format(value,',').replace(',','_') if isinstance(value,int) else json.dumps(value,ensure_ascii=False)
  lines.append('    '+key+': '+literal+',')
 return '\n'.join(lines+['  },'])+'\n'
def render(text,rows,today):
 desired=public_rows(rows,today);seen=set();changes=[]
 original={r['name'] for group in parse_rooms(text).values() for r in group}
 assert not any(name in original and price==0 for name,price,*_ in rows),'Existing public room has no price; review before unlisting'
 array=re.compile(r'(export const rooms([A-J]) = \[\n)(.*?)(^\])',re.M|re.S)
 room_pattern=re.compile(r'^  \{\n.*?^  \},?\n',re.M|re.S)
 def group(match):
  letter=match[2];body=match[3]
  def existing(found):
   block=found[0];name=json.loads(re.search(r'\bname:\s*("[^"]+")',block)[1])
   assert name not in seen;seen.add(name)
   if name not in desired:changes.append({'name':name,'removed':True});return ''
   before=parse_rooms('export const rows = [\n'+block+'];')['rows'][0]
   updated=block
   for key in ['size','availableAt','normalPrice']:updated=update_property(updated,key,desired[name][key])
   delta={key:[before[key],desired[name][key]] for key in ['size','availableAt','normalPrice'] if before[key]!=desired[name][key]}
   if delta:changes.append({'name':name,'fields':delta})
   return updated
  body=room_pattern.sub(existing,body)
  for name in sorted(desired):
   if name.startswith(letter) and name not in seen:
    body+=new_room(desired[name]);seen.add(name);changes.append({'name':name,'added':True})
  return match[1]+body+match[4]
 after,count=array.subn(group,text);assert count==10,'Expected the existing ten building arrays'
 parsed=parse_rooms(after);actual={r['name']:r for rooms in parsed.values() for r in rooms}
 assert set(actual)==set(desired),'Rendered room inventory differs from the database'
 for name,row in desired.items():
  for key in ['size','availableAt','normalPrice']:assert actual[name][key]==row[key]
 return after,changes
def plan():
 repository();before=(ROOT/'src/rooms.js').read_text();rows=live_rooms()
 today=(datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(hours=8)).date().isoformat()
 after,changes=render(before,rows,today)
 with storage() as c:save(c,'plan',{'before':before,'after':after,'before_hash':sha(before),'after_hash':sha(after),'rows':rows,'today':today,'changes':changes})
 print('DATABASE_ROOMS',len(rows),'CHANGED_ROOMS',len(changes))
 for change in changes:print(json.dumps(change,ensure_ascii=False))
def inspect_source():
 rows=live_rooms()
 for name,price,size,image,available in rows:print(json.dumps({'name':name,'price':price,'size':size,'available':available}))
def units():
 result=command(['rg','-n','basePriceIDR.*(1000|1_000)|BasePriceIDR.*(1000|1_000)|1000.*basePriceIDR|1_000.*BasePriceIDR',str(ROOT.parent/'kostjc'),'-g','*.go','-g','*.svelte','-g','*.js'],timeout=30)
 print(result.stdout[:10000])
def apply():
 repository()
 with storage() as c:
  plan=load(c,'plan');path=ROOT/'src/rooms.js';assert sha(path.read_text())==plan['before_hash'],'Room file changed since preview'
  assert live_rooms()==plan['rows'],'Database changed since preview; refresh the plan'
  staged=path.with_suffix('.js.staged');assert not staged.exists();staged.write_text(plan['after']);staged.replace(path)
  print('APPLIED_PUBLIC_ROOM_STATE',len(plan['rows']),'rooms')
def verify():
 with storage() as c:
  plan=load(c,'plan');assert sha((ROOT/'src/rooms.js').read_text())==plan['after_hash'],'Room data differs from the reviewed database export'
  before=parse_rooms(plan['before']);after=parse_rooms(plan['after'])
  original={r['name']:r for rooms in before.values() for r in rooms};updated={r['name']:r for rooms in after.values() for r in rooms}
  for name in set(original)&set(updated):
   for key,value in original[name].items():
    if key not in ('size','availableAt','normalPrice'):assert updated[name][key]==value,'Unrelated room content changed'
  print('VERIFIED',len(updated),'rooms; existing images, facilities and other room fields preserved')
if __name__=='__main__':
 {'inspect':inspect,'source':inspect_source,'units':units,'plan':plan,'apply':apply,'verify':verify}[sys.argv[1]]()
