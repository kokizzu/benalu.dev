"""Build, publish and upload the reviewed public room update."""
import hashlib,json,re,subprocess,sys
import room_state as state

ROOT=state.ROOT
PATHS=['.gitignore','Makefile','scripts/room_state.py','scripts/test_room_state.py','scripts/publish_rooms.py','src/rooms.js','rollup.config.js']
def run(args):
 return subprocess.run(args,cwd=ROOT,check=True,text=True)
def artifacts():
 return {str(p.relative_to(ROOT/'public')):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT/'public').rglob('*')) if p.is_file() and p.name!='.DS_Store'}
def target():
 text=(ROOT/'deploy.sh').read_text()
 match=re.search(r'rsync\s+[^\n]*?public/\s+(\S+)',text)
 assert match,'Expected existing deployment destination'
 dest=match[1];assert re.fullmatch(r'[\w.@-]+:/[\w/.-]+',dest)
 return dest
def build():
 state.verify();run(['npm','run','build'])
 with state.storage() as c:state.save(c,'artifacts',artifacts())
def review():
 state.repository();state.verify()
 assert not state.command(['git','diff','--cached','--name-only']).stdout.strip(),'Existing staged work must be preserved'
 run(['git','diff','--check'])
 run(['git','add','--']+PATHS)
 run(['git','diff','--cached','--stat'])
 run(['git','diff','--cached','--','src/rooms.js','rollup.config.js','.gitignore','Makefile'])
def push():
 remote,branch=state.repository();state.verify()
 staged=state.command(['git','diff','--cached','--name-only']).stdout.splitlines()
 assert staged and set(staged)<=set(PATHS),'Unexpected staged selection'
 run(['git','diff','--cached','--check'])
 run(['git','commit','-m','Refresh public room state from production kostjc'])
 run(['git','push',remote,'HEAD:refs/heads/'+branch])
 print('PUBLISHED_COMMIT',state.command(['git','rev-parse','--short','HEAD']).stdout.strip())
def sync(preview):
 with state.storage() as c:
  assert artifacts()==state.load(c,'artifacts'),'Build files changed; rebuild first'
  if not preview:assert artifacts()==state.load(c,'upload-preview'),'Preview upload first'
  args=['rsync','-ar','--exclude=.DS_Store']
  if preview:args+=['--dry-run','--itemize-changes']
  # Hide connection details from output; retain bounded diagnostics on failure.
  result=subprocess.run(args+['public/',target()],cwd=ROOT,capture_output=True,text=True)
  assert result.returncode==0,'Upload failed (connection details withheld)'
  print(result.stdout)
  state.save(c,'upload-preview' if preview else 'uploaded',artifacts())
  if not preview:
   host,path=target().split(':',1)
   manifest=''.join(value+'  '+name+'\n' for name,value in artifacts().items() if name in ['build/bundle.js','build/bundle.css','index.html'])
   result=subprocess.run(['ssh','-o','BatchMode=yes',host,'cd '+path+' && sha256sum -c -'],input=manifest,capture_output=True,text=True)
   assert result.returncode==0,'Remote asset verification failed'
   print(result.stdout)
   print('UPLOAD_VERIFIED')
if __name__=='__main__':
 {'build':build,'review':review,'push':push,'preview':lambda:sync(True),'upload':lambda:sync(False)}[sys.argv[1]]()
