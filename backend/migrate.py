"""Safe additive migrations for the existing application database."""

from sqlalchemy import inspect, text

from backend.database import engine


COLUMNS = {
    "documents": {
        "access_scope": "VARCHAR(32) NOT NULL DEFAULT 'company_policy'",
        "target_user_id": "VARCHAR(255)",
        "uploaded_by_user_id": "VARCHAR(255)",
        "processing_status": "VARCHAR(20) NOT NULL DEFAULT 'ready'",
        "processing_error": "TEXT",
        "indexed_at": "TIMESTAMP",
    },
    "chat_history": {
        "order_state": "TEXT",
        "sources_json": "TEXT",
    },
}

INDEXES = {
    "ix_documents_access_scope": ("documents", "access_scope"),
    "ix_documents_target_user_id": ("documents", "target_user_id"),
    "ix_documents_uploaded_by_user_id": ("documents", "uploaded_by_user_id"),
    "ix_documents_processing_status": ("documents", "processing_status"),
}


def run(connection_engine=engine):
    inspector = inspect(connection_engine)
    existing_tables = set(inspector.get_table_names())

    with connection_engine.begin() as connection:
        for table, columns in COLUMNS.items():
            if table not in existing_tables:
                continue
            existing_columns = {
                column["name"] for column in inspect(connection).get_columns(table)
            }
            for name, definition in columns.items():
                if name in existing_columns:
                    continue
                connection.execute(text(
                    f"ALTER TABLE {table} ADD COLUMN {name} {definition}"
                ))
                print(f"Added {table}.{name}")

        for index_name, (table, column) in INDEXES.items():
            if table not in existing_tables:
                continue
            existing_indexes = {
                index["name"] for index in inspect(connection).get_indexes(table)
            }
            if index_name not in existing_indexes:
                connection.execute(text(
                    f"CREATE INDEX {index_name} ON {table} ({column})"
                ))
                print(f"Created {index_name}")


if __name__ == "__main__":
    run()
