"""Tests contain only constructed synthetic sentinel values."""
import shutil
import subprocess
from pathlib import Path
import tempfile
import unittest
from tools import audit_public as a

class PublicAudit(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.outer=Path(tmp.name)
        self.root=self.outer/'repo'
        self.root.mkdir()
        self.block='SYNTHETIC'+'-DENY-SENTINEL'
        self.deny=self.outer/'deny.txt'
        self.deny.write_text(self.block,encoding='utf8')

    def create(self,name,text):
        path=self.root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(text,encoding='utf8')
        return path

    def scan(self):
        return a.scan(self.root,a.load_terms(self.deny,self.root))

    def test_all_files_and_redaction(self):
        self.create('src.py','print("Synthetic example")')
        self.create('.gitignore','*.junk')
        self.create('untracked.txt',self.block)
        report=self.scan()
        self.assertEqual({f['path'] for f in report['files']},{'src.py','.gitignore'})
        self.assertEqual(report['alerts'][0]['rules'],['private-denylist-match'])
        self.assertNotIn('untracked.txt',str(report['alerts']))
        self.assertNotIn(self.block,str(report))

    def test_private_directories_binary_and_runtime(self):
        self.create('vault/something.txt','sample')
        self.create('archive.sqlite','sample')
        self.create('image.png','sample')
        self.create('nottext.md',chr(0))
        rules={r for alert in self.scan()['alerts'] for r in alert['rules']}
        self.assertTrue({'private-or-generated-directory','runtime-or-secret-file',
                         'unsupported-file-type','binary-control-bytes'} <= rules)

    def test_sensitive_content_patterns(self):
        self.create('a.txt','owner'+'@'+'not-a-reserved-example.invalid-domain.org')
        self.create('b.txt','C:'+chr(92)+'Users'+chr(92)+'SyntheticUser'+chr(92)+'folder')
        self.create('c.txt','key = "'+'sk-'+'ExampleRandomString1234567890'+'"')
        self.create('d.txt','-----BEGIN '+'PRIVATE KEY-----')
        self.create('e.txt','data:'+'image/png;base64,'+'YWJj')
        rules={r for alert in self.scan()['alerts'] for r in alert['rules']}
        self.assertTrue({'email-address','absolute-private-path','credential-shape',
                         'private-key-pem','embedded-image'} <= rules)

    def test_expected_paths_and_external_denylist(self):
        self.create('public_memory/importer.py','synthetic source')
        self.create('tests/test_importer.py','synthetic source')
        self.create('unknown.py','synthetic source')
        report=a.scan(self.root,a.load_terms(self.deny,self.root),allowed_paths=a.PUBLIC_TEXT_PATHS)
        self.assertEqual({i['path'] for i in report['files']},{'public_memory/importer.py','tests/test_importer.py'})
        self.assertIn('unlisted-public-source-path',str(report['alerts']))
        internal=self.create('terms.txt',self.block)
        with self.assertRaises(ValueError):
            a.load_terms(internal,self.root)

    @unittest.skipUnless(shutil.which('git'),'git not available for local metadata test')
    def test_fresh_git_and_block_unknown_objects_remotes(self):
        def git(*args,input=None):
            return subprocess.run(['git','-C',str(self.root),*args],input=input,text=True,
                                  capture_output=True,check=True)
        git('init')
        self.assertEqual(a.git_check(self.root,None),[])
        git('hash-object','-w','--stdin',input='synthetic unreviewed object')
        self.assertIn('nonempty-git-object-store-before-review',a.git_check(self.root,None))
        git('remote','add','fake','https://example.invalid/test')
        self.assertIn('remote-present',a.git_check(self.root,None))

    @unittest.skipUnless(shutil.which('git'),'git not available for local metadata test')
    def test_reviewed_neutral_root_only(self):
        def git(*args):
            return subprocess.run(['git','-C',str(self.root),*args],text=True,
                                  capture_output=True,check=True).stdout.strip()
        git('init')
        self.create('a.py','print("synthetic")')
        git('add','a.py')
        git('-c','user.name='+a.NEUTRAL_IDENTITY[0],'-c','user.email='+a.NEUTRAL_IDENTITY[1],
            '-c','commit.gpgsign=false','commit','-m','synthetic reviewed root')
        public_root=git('rev-parse','HEAD')
        self.assertEqual(a.git_check(self.root,public_root),[])
        self.assertIn('unexpected-git-history',a.git_check(self.root,None))
        self.assertIn('unapproved-git-history-root',a.git_check(self.root,'0'*len(public_root)))
        self.create('a.py','changed')
        self.assertIn('committed-tree-and-working-tree-differ',a.git_check(self.root,public_root))

    @unittest.skipUnless(shutil.which('git'),'git not available for local metadata test')
    def test_explicit_reviewed_two_commit_chain(self):
        def git(*args):
            return subprocess.run(['git','-C',str(self.root),*args],text=True,
                                  capture_output=True,check=True).stdout.strip()
        def commit():
            git('add','a.py')
            git('-c','user.name='+a.NEUTRAL_IDENTITY[0],'-c','user.email='+a.NEUTRAL_IDENTITY[1],
                '-c','commit.gpgsign=false','commit','-m','synthetic reviewed source')
            return git('rev-parse','HEAD')
        git('init')
        git('config','core.autocrlf','false')
        file=self.create('a.py','first')
        initial_files=self.scan()['files']
        root=commit()
        self.assertFalse(a.reviewed_tree(self.root,root,initial_files))
        file.write_text('second',encoding='utf8')
        self.assertFalse(a.git_check(self.root,root,prepare_next=True))
        self.assertIn('committed-tree-and-working-tree-differ',a.git_check(self.root,root))
        final_files=self.scan()['files']
        head=commit()
        self.assertFalse(a.git_check(self.root,root,head))
        self.assertFalse(a.reviewed_tree(self.root,head,final_files))
        self.assertFalse(a.reviewed_tree(self.root,root,initial_files))
        self.assertTrue(a.reviewed_tree(self.root,head,initial_files))
        self.assertIn('multi-commit-history-needs-separate-review',a.git_check(self.root,root))
        self.assertIn('unapproved-git-head',a.git_check(self.root,root,'0'*len(head)))
        git('branch','extra')
        self.assertIn('unexpected-git-refs',a.git_check(self.root,root,head))

    @unittest.skipUnless(shutil.which('git'),'git not available for local metadata test')
    def test_explicit_reviewed_three_commit_chain(self):
        def git(*args):
            return subprocess.run(['git','-C',str(self.root),*args],text=True,
                                  capture_output=True,check=True).stdout.strip()
        def commit(text, identity=a.NEUTRAL_IDENTITY):
            self.create('a.py',text)
            manifest=self.scan()['files']
            git('add','a.py')
            git('-c','user.name='+identity[0],'-c','user.email='+identity[1],
                '-c','commit.gpgsign=false','commit','-m','synthetic source')
            return git('rev-parse','HEAD'),manifest
        git('init')
        git('config','core.autocrlf','false')
        # First commit with historical Mnemosyne Template identity, then RecallLeaf Template
        root,first=commit('one', ('Mnemosyne Template', 'template@localhost'))
        middle,second=commit('two', ('Mnemosyne Template', 'template@localhost'))
        self.create('a.py','three')
        self.assertFalse(a.git_check(self.root,root,middle,prepare_next=True))
        head,third=commit('three', a.NEUTRAL_IDENTITY)
        self.assertFalse(a.git_check(self.root,root,head,known_public_middle=middle))
        self.assertTrue(a.git_check(self.root,root,head))
        self.assertTrue(a.git_check(self.root,root,head,known_public_middle=middle,prepare_next=True))
        for rev,inventory in ((root,first),(middle,second),(head,third)):
            self.assertFalse(a.reviewed_tree(self.root,rev,inventory))
        self.assertTrue(a.reviewed_tree(self.root,middle,third))

    @unittest.skipUnless(shutil.which('git'),'git not available for local metadata test')
    def test_second_commit_identity_is_checked(self):
        def git(*args):
            return subprocess.run(['git','-C',str(self.root),*args],text=True,
                                  capture_output=True,check=True).stdout.strip()
        def commit(identity):
            git('add','a.py')
            git('-c','user.name='+identity,'-c','user.email='+a.NEUTRAL_IDENTITY[1],
                '-c','commit.gpgsign=false','commit','-m','synthetic history')
            return git('rev-parse','HEAD')
        git('init')
        self.create('a.py','first')
        root=commit(a.NEUTRAL_IDENTITY[0])
        self.create('a.py','second')
        head=commit('Synthetic Other Writer')
        self.assertIn('unapproved-reviewed-commit-identity',a.git_check(self.root,root,head))

    def test_manifest_changes_require_review(self):
        f=self.create('a.py','print("synthetic")')
        report=self.scan()
        import json
        manifest=self.outer/'review.json'
        row=dict(report['files'][0],origin=a.REVIEW,license='project-license-pending')
        manifest.write_text(json.dumps({'files':[row]}),encoding='utf8')
        self.assertFalse(a.review_manifest(report,manifest,self.root))
        f.write_text('print("changed")',encoding='utf8')
        self.assertIn('reviewed-file-content-changed',a.review_manifest(self.scan(),manifest,self.root))
        self.create('b.txt','new file')
        self.assertIn('inventory-incomplete-or-extra',a.review_manifest(self.scan(),manifest,self.root))

if __name__=='__main__':
    unittest.main()

