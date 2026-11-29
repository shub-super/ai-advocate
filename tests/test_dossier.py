from app.core import config, db, dossier


def test_dossier_is_case_scoped_and_complete(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "case_state.db")
    conn = db.get_conn()
    db.init_db(conn)
    try:
        conn.execute("INSERT INTO case_profile (case_id, user_id, litigant_name,"
                     " personal_law, vintage) VALUES ('CASE-A','u1','Me','hindu',"
                     "'post_bns')")
        conn.execute("INSERT INTO chronology (case_id, user_id, event_date,"
                     " description, source_doc, provenance) VALUES"
                     " ('CASE-A','u1','2025-03-12','Mediation failed.','o.txt','o.txt')")
        conn.execute("INSERT INTO chronology (case_id, user_id, event_date,"
                     " description, source_doc, provenance) VALUES"
                     " ('CASE-B','u1','2025-04-01','Other case event.','x.txt','x.txt')")
        conn.commit()
        md = dossier.build_dossier(conn, "CASE-A")
        assert "Mediation failed." in md and "2025-03-12" in md
        assert "Other case event." not in md and "CASE-B" not in md.replace(
            "CASE-A", "")
        assert "Me" in md and "hindu" in md
    finally:
        conn.close()
