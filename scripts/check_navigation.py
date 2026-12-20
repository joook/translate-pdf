"""Compare bookmarks and per-page link destinations for a contiguous PDF excerpt."""
import argparse
from pathlib import Path
from book import pdf


def verify(source, output, first):
    start = first - 1
    end = start + len(output)
    if start < 0 or end > len(source):
        raise ValueError("Excerpt outside source page range")
    # Count only parents included in this excerpt, e.g. omit a missing Part.
    parents = {}
    expected = []
    for level, _, page in source.get_toc():
        parents = {k: v for k, v in parents.items() if k < level}
        parents[level] = start < page <= end
        if parents[level]:
            expected.append((sum(parents.values()), page - start))
    actual = [(level, page) for level, _, page in output.get_toc()]
    errors = []
    if actual != expected:
        errors.append("Bookmark levels or page numbers differ")
    count = 0
    for page in output:
        original = source[start + page.number].get_links()
        wanted = {a.get('uri') or a['page'] - start for a in original
                  if a.get('uri') or not a.get('file') and start <= a.get('page', -1) < end}
        links = page.get_links()
        count += len(links)
        found = {a.get('uri') or a.get('page', -1) for a in links}
        if found != wanted:
            errors.append(f"Page {page.number + 1}, missing {wanted-found}, extra {found-wanted}")
    if errors:
        raise ValueError("\n".join(errors))
    print(f"{len(output)} pages, {len(actual)} bookmarks, {count} links")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--first", type=int, default=1, help="First source page, one-based")
    args = parser.parse_args()
    with pdf.open(args.source) as src, pdf.open(args.output) as dst:
        verify(src, dst, args.first)
