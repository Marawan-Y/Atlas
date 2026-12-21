PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS company(
 lei TEXT PRIMARY KEY NOT NULL, uuid TEXT UNIQUE NOT NULL, name TEXT, namekey TEXT,
 city TEXT, postcode TEXT, state TEXT, status TEXT, registry_url TEXT, part TEXT,
 website TEXT, site_basis TEXT, industry TEXT, board TEXT, board_basis TEXT,
 brand TEXT, form TEXT, street TEXT, registered TEXT, raw_city TEXT, raw_state TEXT,
 parent TEXT, parent_country TEXT, sector TEXT, scope TEXT, updated TEXT, reg_no TEXT,
 result TEXT DEFAULT 'pending', checked TEXT DEFAULT '', due INTEGER DEFAULT 0,
 verified INTEGER DEFAULT 0, readable INTEGER DEFAULT 0, provider TEXT DEFAULT '',
 detail TEXT DEFAULT '{}', reason TEXT DEFAULT '',search TEXT);
CREATE INDEX IF NOT EXISTS names ON company(namekey,postcode);
CREATE INDEX IF NOT EXISTS geo ON company(city,state,status);
CREATE INDEX IF NOT EXISTS stages ON company(status,result);
CREATE INDEX IF NOT EXISTS sectors ON company(sector);
CREATE INDEX IF NOT EXISTS regions ON company(state,city);
CREATE TABLE IF NOT EXISTS evidence(
 lei TEXT REFERENCES company, source TEXT, source_url TEXT, website TEXT,
 industry TEXT, basis TEXT, recorded TEXT,
 PRIMARY KEY(lei,source,source_url,website,industry));
CREATE TABLE IF NOT EXISTS event(time TEXT, kind TEXT, subject TEXT, message TEXT);
CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY,kind TEXT,started TEXT,finished TEXT,total INTEGER,issues TEXT);
CREATE TABLE IF NOT EXISTS task(lei TEXT PRIMARY KEY REFERENCES company,run INTEGER REFERENCES runs,
 phase TEXT,tries INTEGER DEFAULT 0,ready INTEGER DEFAULT 0,priority INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS dispatch ON task(phase,ready,priority DESC,lei);
CREATE TABLE IF NOT EXISTS attempt(run INTEGER,lei TEXT,try INTEGER,outcome TEXT,reason TEXT,stamp TEXT);
CREATE INDEX IF NOT EXISTS history ON attempt(lei,stamp);
CREATE TABLE IF NOT EXISTS fact(lei TEXT REFERENCES company,kind TEXT,value TEXT,url TEXT,basis TEXT,confidence TEXT,first_seen TEXT,last_seen TEXT,PRIMARY KEY(lei,kind,value,url,basis));
CREATE INDEX IF NOT EXISTS facets ON fact(kind,value,lei);
CREATE TABLE IF NOT EXISTS archive(lei TEXT,checked TEXT,payload TEXT);
CREATE TABLE IF NOT EXISTS health(host TEXT PRIMARY KEY,ok INTEGER,errors INTEGER,last TEXT,until INTEGER,spacing REAL);
CREATE INDEX IF NOT EXISTS lane ON task(phase,priority DESC,ready,lei);

-- V3 source staging is separate from all production evidence and queue leases.
CREATE TABLE IF NOT EXISTS v3_batch(
 id INTEGER PRIMARY KEY, source TEXT NOT NULL, stamp TEXT NOT NULL, version TEXT,
 rows_seen INTEGER, linked INTEGER, seconds REAL, error TEXT);
CREATE INDEX IF NOT EXISTS v3_history ON v3_batch(source,id);
CREATE TABLE IF NOT EXISTS v3_lead(
 batch INTEGER REFERENCES v3_batch, lei TEXT REFERENCES company, domain TEXT,
 website TEXT, proof TEXT, basis TEXT, weight INTEGER,
 PRIMARY KEY(batch,lei,domain,proof));
CREATE INDEX IF NOT EXISTS v3_entity ON v3_lead(lei,domain);
CREATE VIEW IF NOT EXISTS v3_current AS
 SELECT l.*,b.source FROM v3_lead l JOIN v3_batch b ON b.id=l.batch
 WHERE l.batch IN (SELECT max(id) FROM v3_batch WHERE error='' GROUP BY source);
CREATE TABLE IF NOT EXISTS v3_sample(
 lei TEXT PRIMARY KEY REFERENCES company, stratum TEXT, baseline TEXT, ordinal INTEGER UNIQUE);
CREATE TABLE IF NOT EXISTS v3_probe(
 id INTEGER PRIMARY KEY, lei TEXT REFERENCES company, domain TEXT, stamp TEXT, mode TEXT,
 verdict TEXT, reason TEXT, proof TEXT, seconds REAL, promoted INTEGER);
CREATE INDEX IF NOT EXISTS v3_checks ON v3_probe(lei,domain,id);
CREATE TABLE IF NOT EXISTS v3_label(
 lei TEXT REFERENCES v3_sample, domain TEXT, correct INTEGER CHECK(correct IN (0,1)),
 stamp TEXT, PRIMARY KEY(lei,domain));
CREATE TABLE IF NOT EXISTS v3_choice(
 lei TEXT PRIMARY KEY REFERENCES company, domain TEXT, website TEXT, source TEXT,
 proof TEXT, basis TEXT, weight INTEGER, alternatives INTEGER);
CREATE TABLE IF NOT EXISTS v3_lookup(
 lei TEXT PRIMARY KEY REFERENCES v3_sample, stamp TEXT, hits INTEGER);
