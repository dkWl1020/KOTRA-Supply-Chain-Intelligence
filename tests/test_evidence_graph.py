import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from api.evidence_graph import network


class GraphTests(unittest.TestCase):
    def test_cycles_direction_time_demo_and_missing_evidence(self):
        with tempfile.TemporaryDirectory()as t:
            p=Path(t)/'fixture.sqlite'
            with closing(sqlite3.connect(p))as db,db:
                db.executescript('''CREATE TABLE companies(company_id,name_en,name_ko,is_demo);
                  CREATE TABLE relationships(relationship_id,from_company_id,to_company_id,record_basis,valid_from,valid_to);
                  CREATE TABLE evidence(record_id,evidence_id,excerpt,support_type,source_id,record_type);
                  CREATE TABLE sources(source_id,url,title,retrieved_at);''')
                db.executemany('INSERT INTO companies VALUES(?,?,?,?)',[(str(i),str(i),'',int(i==4))for i in range(5)])
                rows=[('a','0','1','reported','2020-01-01',''),('b','1','2','verified','',''),('c','2','0','reported','',''),
                      ('d','2','3','reported','','2020-01-01'),('e','0','4','reported','',''),('f','0','3','reported','','')]
                db.executemany('INSERT INTO relationships VALUES(?,?,?,?,?,?)',rows)
                db.execute("INSERT INTO sources VALUES('s','https://example.invalid/fixture','Fixture','2020-01-01')")
                db.executemany('INSERT INTO evidence VALUES(?,?,?,?,?,?)',[(r[0],r[0],'fixture','reported','s','relationships')for r in rows[:-1]])
            before=p.read_bytes();one=network(p,'0',1,'2026-12-01');three=network(p,'0',3,'2026-12-01')
            self.assertEqual(len(one['edges']),1);self.assertEqual({r['id']for r in three['nodes']},{'0','1','2'})
            self.assertEqual(len(three['edges']),3);self.assertEqual(p.read_bytes(),before)
            with self.assertRaises(ValueError):network(p,'0',4)
