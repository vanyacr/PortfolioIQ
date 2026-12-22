from src.demo import LOCAL_DIR, open_workspace

if __name__ == "__main__":
    for mode in ("demo", "local"):
        open_workspace(mode)
    print(f"Demo and local SQLite databases are ready in {LOCAL_DIR}")
