from app.core.config import Settings


def test_database_url_scheme_is_normalised_for_psycopg3():
    assert Settings(database_url="postgresql://u:p@h/db").database_url == "postgresql+psycopg://u:p@h/db"
    assert Settings(database_url="postgres://u:p@h/db").database_url == "postgresql+psycopg://u:p@h/db"
    assert Settings(database_url="sqlite:///x.db").database_url == "sqlite:///x.db"
    assert Settings(database_url="postgresql+psycopg://u:p@h/db").database_url.count("+psycopg") == 1
