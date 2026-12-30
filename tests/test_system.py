import os, shutil, subprocess, sys, tempfile, threading, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
KIT = BASE / 'shared-memory'
CLI = 'shared-memory/scripts/memory.py'
PY = [sys.executable,'-I','-X','utf8']
LAB = None
A = '北岛 计划'
B = '北岛 二组'
ACT = '工具丙'
def run(p,*args,rc=0):
    r=subprocess.run([*PY,*map(str,args)],cwd=p,capture_output=True,encoding='utf8',timeout=20)
    msg=r.stdout+r.stderr
    if r.returncode not in (rc if isinstance(rc,tuple) else (rc,)):
        raise AssertionError((r.args,r.returncode,msg))
    return r.returncode,msg
def files(p):
    return {i.relative_to(p).as_posix():i.read_bytes() for i in p.rglob('*') if i.is_file()}
def rt(p):return p.read_text('utf8')
def edit(p,old,new):
    s=rt(p)
    assert old in s,old
    p.write_bytes(s.replace(old,new,1).encode())
def plus(p,note):
    p.write_bytes((rt(p).rstrip()+'\n'+note+'\n').encode())
def install(p):
    run(p,KIT/'scripts/memory.py','init',A)
def mod(p,code,rc):
    return run(p,'-c',"import runpy,os,sys\nfrom unittest.mock import patch\nm=runpy.run_path('"+CLI+"')\n"+code,rc=rc)

class System(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=LAB,prefix='独立 测试 ')
        self.addCleanup(temp.cleanup)
        self.top=Path(temp.name)
        self.d=self.top/'库 1'
        self.d.mkdir()
        install(self.d)
        self.h=self.d/'memory'
        self.a=self.h/'projects'/A/'PROJECT.md'
        self.b=self.h/'projects'/B/'PROJECT.md'
        self.index=self.h/'CURRENT.md'
        self.profile=self.h/'PREFERENCES.md'
        self.work=self.h/'work'
    def cli(self,*args,rc=0):
        return run(self.d,CLI,*args,rc=rc)[1]
    def begin(self,who=ACT,profile=False):
        output=self.cli('begin',who,*(['--profile'] if profile else []))
        draft=self.d/output.splitlines()[0].split(' ',1)[1]
        self.assertEqual(rt(draft),rt(draft.with_name('base.md')))
        return draft
    def save(self,who=ACT,rc=0):
        return self.cli('save',who,rc=rc)
    def test_01_empty_install(self):
        self.assertEqual(files(self.d/'shared-memory'),{k:v for k,v in files(KIT).items() if k in ('SKILL.md','scripts/memory.py','references/save.md','agents/openai.yaml')})
        self.assertEqual(1,len({rt(self.d/n) for n in ('CLAUDE.md','GEMINI.md','AGENTS.md')}))
        self.assertIn('v0',rt(self.a))
        self.assertIn(self.a.relative_to(self.d).as_posix(),rt(self.index))
        self.assertNotIn(str(self.d),rt(self.index))
        self.assertEqual(rt(self.h/'.gitignore'),"*\n")
    def test_02_no_overwrite(self):
        for item in ['CLAUDE.md','GEMINI.md','AGENTS.md','memory','shared-memory']:
            other=self.top/('copy-'+item)
            other.mkdir()
            (other/item).write_bytes(b'untouched')
            before=files(other)
            run(other,KIT/'scripts/memory.py','init',A,rc=2)
            self.assertEqual(files(other),before)
        old=files(self.d)
        self.cli("init",B,rc=2)
        self.assertEqual(old,files(self.d))
    def test_03_unzipped_in_place(self):
        other=self.top/'unpacked'
        shutil.copytree(KIT,other/'shared-memory')
        run(other,CLI,'init',A)
        self.assertIn(A,run(other,CLI,'show')[1])
        run(other/'shared-memory','scripts/memory.py','init',B,rc=2)
        self.assertFalse((other/'shared-memory/memory').exists())
    def test_04_readonly_and_wrong_root(self):
        before=files(self.d)
        for x in range(2):
            self.assertIn(A,self.cli('show'))
        run(self.h,self.d/CLI,'begin',ACT,rc=2)
        self.assertEqual(before,files(self.d))
    def test_05_write_version_history(self):
        base=self.a.read_bytes()
        d=self.begin()
        edit(d,'暂无。','目录清单 v17 ｜ 待审 ｜ 资料/清单-v17.txt')
        edit(d,'未定。','绿纸，原因是灰纸用尽。')
        self.assertIn('已保存并核验',self.save())
        self.assertIn('版本 v1 ｜ '+ACT,rt(self.a))
        self.assertIn('v17',rt(self.a))
        self.assertEqual(d.with_name('base.md').read_bytes(),base)
        self.assertIn(d.parent.name,rt(self.a).splitlines()[1])
        self.assertTrue(d.with_name('saved.json').exists())
        d2=self.begin('新会话')
        edit(d2,'绿纸','白纸')
        self.save('新会话')
        self.assertIn('v2',rt(self.a))
        self.assertIn('绿纸',rt(d2.with_name('base.md')))
        d3=self.begin()
        edit(d3,'白纸','绿纸')
        self.save()
        self.assertIn('版本 v3',rt(self.a))
        self.assertIn('绿纸',rt(self.a))
    def test_06_profile_isolation(self):
        edit(self.begin(profile=True),'暂无。','优先简体中文。')
        self.save()
        plus(self.begin(),'只在甲项目')
        self.save()
        original=self.a.read_bytes()
        self.cli('new',B)
        self.assertNotIn('只在甲项目',self.cli('show'))
        self.assertIn('优先简体中文。',self.cli('show'))
        plus(self.begin(),'乙项目自己的方案')
        self.save()
        self.cli('switch',A)
        self.assertEqual(original,self.a.read_bytes())
        self.assertNotIn('乙项目',self.cli('show'))
        self.assertNotIn('只在甲',rt(self.profile))
        before=files(self.d)
        self.cli('new',B,rc=2)
        self.cli('switch','无此项目',rc=2)
        self.assertEqual(before,files(self.d))
    def test_07_switch_and_back(self):
        draft=self.begin()
        plus(draft,'旧窗口')
        self.cli('new',B)
        original=rt(self.a),rt(self.b)
        self.save(rc=3)
        self.cli('switch',A)
        self.save(rc=3)
        self.assertEqual(original,(rt(self.a),rt(self.b)))
        self.assertIn('旧窗口',rt(draft))
        self.cli('park',ACT)
        self.assertTrue(draft.exists())
        self.assertNotEqual(self.begin(),draft)
    def test_08_same_actor_busy(self):
        draft=self.begin()
        plus(draft,'继续我的')
        self.cli('begin',ACT,rc=2)
        self.cli('begin',ACT,'--profile',rc=2)
        self.assertIn(draft.parent.name,self.cli('pending',ACT))
        self.save('另一位',rc=2)
        self.save()
        self.save(rc=2)
        self.assertIn('v1',rt(self.a))
    def test_09_stale_without_version(self):
        plus(self.begin(),'迟到的建议')
        plus(self.a,'同版外部变化')
        old=rt(self.a)
        self.save(rc=3)
        self.assertEqual(old,rt(self.a))
    def test_10_invalid_drafts(self):
        d=self.begin()
        orig=self.a.read_bytes()
        s=rt(d)
        for bad in ('',s,s+'\n\n',s.replace('v0','v9'),s.replace(A,B),s.replace('## 下一步',''),s.replace('## 已作废方案与原因',''),s.replace('确认目标与第一步。',' '),s+'\n## 下一步\n重复',s.replace('暂','\x00'),s.replace('未定。',''),s.replace('## 最新成果','## 自造')):
            d.write_bytes(bad.encode())
            self.save(rc=2)
            self.assertEqual(self.a.read_bytes(),orig)
        d.write_bytes(b'\xef\xbb\xbf'+(s+'已更正\n').replace('\n','\r\n').encode())
        self.save()
        self.assertIn('已更正',rt(self.a))
    def test_11_bad_pointer_or_missing(self):
        old=self.index.read_bytes()
        for bad in [b'',old.replace(b'projects/',b'projects/../'),old.replace(A.encode(),B.encode(),1),old+b'other\n']:
            self.index.write_bytes(bad)
            self.cli('begin',ACT,rc=2)
            self.cli('show',rc=2)
        self.index.write_bytes(old)
        self.a.rename(self.a.with_name('old'))
        self.cli('begin',ACT,rc=2)
        self.assertFalse(self.a.exists())
    def test_12_wrong_title(self):
        edit(self.a,A,B)
        self.cli('begin',ACT,rc=2)
        self.cli('show',rc=2)
    def test_13_names(self):
        for bad in ('../b','..','a/b','c:\\x','a\nb','NUL','COM1.txt','Lpt1','CON .txt','x.','x ','a*','w|e'):
            self.cli('new',bad,rc=2)
        self.assertEqual([A],[p.name for p in self.a.parent.parent.iterdir()])
    def test_14_cross_library_copy(self):
        d=self.begin()
        plus(d,'拒绝移植')
        z=self.top/'second'
        z.mkdir()
        install(z)
        shutil.copytree(d.parent,z/'memory/work'/d.parent.name)
        slot,=self.work.glob('*.json')
        shutil.copy2(slot,z/'memory/work'/slot.name)
        self.assertIn('所属库',run(z,CLI,'save',ACT,rc=2)[1])
        self.assertNotIn('拒绝移植',rt(z/self.a.relative_to(self.d)))
    def test_15_origin_corruption(self):
        d=self.begin()
        plus(d,'原稿')
        info=d.with_name('origin.json')
        original=info.read_bytes()
        info.write_bytes(b'{}')
        self.save(rc=2)
        info.write_bytes(original)
        plus(d.with_name('base.md'),'破损')
        self.save(rc=2)
        self.assertNotIn('原稿',rt(self.a))
    def test_16_hardlink(self):
        for p in [self.begin(),self.a]:
            external=self.top/p.name
            os.link(p,external)
            self.save(rc=2)
            self.assertEqual(p.read_bytes(),external.read_bytes())
            external.unlink()
    def test_17_failure_before_replace(self):
        d=self.begin()
        plus(d,'到此为止')
        old=rt(self.a)
        mod(self.d,"with patch.object(os,'replace',side_effect=PermissionError('simulated')):\n try:m['save']('工具丙')\n except PermissionError:sys.exit(7)",7)
        self.assertEqual(old,rt(self.a))
        self.assertTrue(d.exists())
        self.save()
        self.assertIn('到此为止',rt(self.a))
    def test_18_crash_during_lock(self):
        plus(self.begin(),'进程中断')
        mod(self.d,"with m['locked']():os._exit(7)",7)
        self.save()
        self.assertIn('进程中断',rt(self.a))
    def test_19_crash_after_replace(self):
        d=self.begin()
        plus(d,'不可重放')
        mod(self.d,"orig=os.replace\ndef crash(a,b):\n orig(a,b)\n os._exit(9)\nos.replace=crash\nwith m['locked']():m['save']('工具丙')",9)
        old=rt(self.a)
        self.assertIn('不可重放',old)
        self.assertFalse(d.with_name('saved.json').exists())
        self.assertIn('补回执',self.save())
        self.assertEqual(old,rt(self.a))
        self.assertTrue(d.with_name('saved.json').exists())
    def test_20_draft_edited_during_save(self):
        d=self.begin()
        plus(d,'同时编辑')
        old=rt(self.a)
        mod(self.d,"sync=os.fsync\ndef change(n):\n sync(n)\n with open("+repr(str(d))+",'ab') as f:f.write(b'changed')\nos.fsync=change\ntry:m['save']('工具丙')\nexcept ValueError as e:\n if '仍在修改' in str(e):sys.exit(6)",6)
        self.assertEqual(old,rt(self.a))
    def test_21_profile_conflict(self):
        a,b=self.begin('A',True),self.begin('B',True)
        plus(a,'偏好A')
        plus(b,'偏好B')
        self.save('A')
        self.save('B',3)
        self.assertNotIn('偏好B',rt(self.profile))
        self.assertIn('偏好B',rt(b))
    def test_22_project_profile_parallel(self):
        plus(self.begin('1'),'项目更新')
        plus(self.begin('2',True),'偏好更新')
        with ThreadPoolExecutor(max_workers=2) as t:list(t.map(self.save,['1','2']))
        self.assertIn('项目更新',rt(self.a))
        self.assertIn('偏好更新',rt(self.profile))
    def test_23_concurrent_processes(self):
        events=[]
        for n in range(10):
            barrier=threading.Barrier(3,timeout=15)
            old=rt(self.a)
            def writer(i):
                who='writer'+str(i)
                draft=self.begin(who)
                word=f'winner_{n}_{i}'
                plus(draft,word)
                barrier.wait()
                rc,_=run(self.d,CLI,'save',who,rc=(0,3))
                return (who,rc,word,draft)
            with ThreadPoolExecutor(max_workers=3) as pool:out=list(pool.map(writer,range(3)))
            self.assertEqual(sorted(a[1] for a in out),[0,3,3])
            self.assertIn(f'版本 v{n+1} ',rt(self.a))
            for who,rc,word,draft in out:
                self.assertEqual(word in rt(self.a),rc==0)
                self.assertTrue(word in rt(draft))
                self.assertEqual(old,rt(draft.with_name('base.md')))
                if rc==3:self.cli('park',who)
            events.append([r[1] for r in out])
        print("RACES",events,flush=True)
        _,_,word,_=next(o for o in out if o[1]==3)
        plus(self.begin(),word)
        self.save()
        self.assertEqual(rt(self.a).count('winner_'),11)
    def test_24_same_actor_parallel_begin(self):
        with ThreadPoolExecutor(max_workers=3) as pool:
            results=list(pool.map(lambda _:run(self.d,CLI,'begin','same',rc=(0,2))[0],range(3)))
        self.assertEqual(sorted(results),[0,2,2])
        self.assertEqual(1,len(list(self.work.glob('*/draft.md'))))
    def test_25_git_ignore(self):
        if not shutil.which('git'):self.skipTest('no git')
        plus(self.begin(),'私有')
        subprocess.run(['git','init','--quiet'],cwd=self.d,check=True)
        output=subprocess.check_output(['git','status','--porcelain','--untracked-files=all'],cwd=self.d).decode()
        self.assertFalse(any(x.startswith('?? memory/') for x in output.splitlines()))
        self.assertIn('AGENTS.md',output)
    def test_26_lost_draft_not_stuck(self):
        d=self.begin()
        backup=d.with_name("backup")
        d.rename(backup)
        self.save(rc=2)
        self.cli("park",ACT)
        self.assertTrue(backup.exists())
        self.assertTrue(self.begin().exists())
        self.assertIn('v0',rt(self.a))
    def test_27_unsafe_linked_directory(self):
        root=self.h/'projects'/'意外跳转'
        if os.name=='nt':
            result=subprocess.run(['powershell.exe','-NoProfile','-Command',"New-Item -ItemType Junction -Path 'memory/projects/意外跳转' -Target (Resolve-Path -LiteralPath 'memory/projects/北岛 计划').Path | Out-Null"],cwd=self.d,capture_output=True)
            self.assertEqual(result.returncode,0)
        else:root.symlink_to(self.a.parent,target_is_directory=True)
        self.assertIn('链接',self.cli('switch','意外跳转',rc=2))
        self.assertIn(A,rt(self.index))
    def test_28_switch_during_show(self):
        self.cli('new',B)
        other=self.index.read_bytes()
        self.cli('switch',A)
        code="""orig=m['read']
def hook(p):
 data=orig(p)
 if p==m['INDEX']:p.write_bytes("""+repr(other)+""")
 return data
m['main'].__globals__['read']=hook
sys.argv=['memory.py','show']
try:m['main']()
except ValueError:sys.exit(5)
"""
        _,msg=mod(self.d,code,5)
        self.assertFalse(A in msg and B in msg,msg)
    def test_29_receipt_without_replay_on_bad_readback(self):
        d=self.begin()
        plus(d,'谨慎写入')
        code="""orig=os.replace
def replace(a,b):
 orig(a,b)
 with open(b,'ab') as f:f.write(b'external')
os.replace=replace
try:m['save']('工具丙')
except ValueError as e:
 if '回读不一致' in str(e):sys.exit(5)
"""
        mod(self.d,code,5)
        self.assertFalse(d.with_name('saved.json').exists())
        self.save(rc=3)
        self.assertIn('external',rt(self.a))
    def test_30_profile_header_locked(self):
        d=self.begin(profile=True)
        edit(d,'## 个人偏好','## 下一步')
        self.save(rc=2)
        self.assertIn('v0',rt(self.profile))
    def test_31_file_moves_with_library(self):
        d=self.begin()
        plus(d,'搬移后继续')
        moved=self.top/'新 位置'
        self.d.rename(moved)
        run(moved,CLI,'save',ACT)
        self.assertIn('搬移后继续',run(moved,CLI,'show')[1])
if __name__=='__main__':unittest.main(verbosity=2)
