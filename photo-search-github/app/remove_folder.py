"""Removes a folder from the list: only the search records, never the originals."""

from common import *
from folder_ui import *


def affected(db, root):
    rest = [f for f in folders(db) if f != root]
    return [(i, p) for i, p in db.execute("SELECT id,path FROM files") if inside(p, root) and (not any((inside(p, f) for f in rest)))]


def remove(db, root):
    A = affected(db, root)
    top = db.execute("SELECT coalesce(max(id),0) FROM files").fetchone()[0]
    db.execute("INSERT INTO meta VALUES('last_id',?) ON CONFLICT(k) DO UPDATE SET v=max(v,excluded.v)", (top,))
    db.execute("DELETE FROM folders WHERE path=?", (root,))
    for i, _ in A:
        db.execute("DELETE FROM descs WHERE id=?", (i,))
        db.execute("DELETE FROM files WHERE id=?", (i,))
    db.commit()
    for i, _ in A:
        try:
            os.remove(f"{THUMBS}/{int(i)}.jpg")
        except FileNotFoundError:
            pass
    return len(A)


def main():
    db = connect()
    F = folders(db)
    if not F:
        return tell(T["list_empty"])
    labels = {
        f"{n}. " + (t("disk", name=volname(db, f)) + "/" + f[6:].partition("/")[2] if is_ext(f) else f.replace(os.path.expanduser("~"), "~", 1)): f
        for n, f in enumerate(F, 1)
    }
    c = choose(labels)
    if not c or c not in labels:
        return print(T["cancelled"])
    n = len(affected(db, labels[c]))
    title = c.partition(". ")[2]
    if not ask(t("remove_ask", title=title, n=n), T["remove"]):
        return print(T["cancelled"])
    print(t("removed", n=remove(db, labels[c])))


if __name__ == "__main__":
    main()
