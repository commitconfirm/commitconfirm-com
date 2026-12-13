"""Collapse WordPress categories and tags into the site's single tag set.

The rules are those of the content-model decision:

1. Every used topic category becomes a tag.
2. A WordPress tag survives only if it is used on two or more posts.
3. A name that is both a category and a tag is one tag.
4. Obvious duplicates fold together (Rules.tag_folds).
5. Categories that describe the kind of post are dropped (Rules.kind_categories).
6. Every post ends with at least one topic tag (Rules.assigned_tags fills gaps).
7. Slugs are lowercase and hyphenated.

Counts are taken over the migrating posts only.
"""
import re

SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
POST_LIST = "/posts/"


class TagError(Exception):
    pass


def build(term_defs, post_terms, rules):
    """term_defs: [(kind, slug, name)], kind is "category" or "tag".
    post_terms: {post slug: [(kind, term slug)]}.

    Returns (rows, post_tags): rows is the old-term table, one dict per old
    term; post_tags maps each post slug to its sorted new tags.
    """
    def target(slug):
        return rules.tag_folds.get(slug, slug)

    used = {}
    for post, terms in post_terms.items():
        for key in terms:
            used.setdefault(key, set()).add(post)

    groups = {}
    for (kind, slug), posts in used.items():
        group = groups.setdefault(target(slug), {"posts": set(), "category": False})
        group["posts"] |= posts
        group["category"] = group["category"] or kind == "category"

    def decide(name):
        group = groups.get(name)
        if group is None:
            return None, "not used on a migrating post"
        if name in rules.kind_categories:
            return None, "describes the kind of post (rule 5)"
        if group["category"]:
            return name, "topic category (rule 1)"
        if len(group["posts"]) >= 2:
            return name, "tag on %d posts (rule 2)" % len(group["posts"])
        return None, "tag on fewer than 2 posts (rule 2)"

    slugs_by_kind = {}
    for kind, slug, _ in term_defs:
        slugs_by_kind.setdefault(slug, set()).add(kind)
    known = {(kind, slug) for kind, slug, _ in term_defs}
    missing = sorted(set(used) - known)
    if missing:
        raise TagError("terms used by posts but not defined in the export: %s" % missing)

    rows = []
    for kind, slug, name in sorted(term_defs, key=lambda t: (t[0], t[1])):
        new, reason = decide(target(slug))
        if target(slug) != slug:
            reason = "duplicate of %s (rule 4); %s" % (target(slug), reason)
        elif new and len(slugs_by_kind[slug]) == 2:
            reason = "category and tag of the same name (rule 3); " + reason
        if new and not SLUG_RE.fullmatch(new):
            raise TagError("tag slug is not lowercase and hyphenated: %r" % new)
        rows.append({
            "type": kind, "old_slug": slug, "old_name": name,
            "posts": len(used.get((kind, slug), ())),
            "new_tag": new or "", "rule": reason,
            "redirect_to": "/tags/%s/" % new if new else POST_LIST,
        })

    post_tags, untagged = {}, []
    for post, terms in post_terms.items():
        tags = {decide(target(slug))[0] for _, slug in terms} - {None}
        if not tags:
            tags = set(rules.assigned_tags.get(post, ()))
            if not tags:
                untagged.append(post)
        for tag in tags:
            if not SLUG_RE.fullmatch(tag):
                raise TagError("tag slug is not lowercase and hyphenated: %r" % tag)
        post_tags[post] = sorted(tags)
    if untagged:
        raise TagError(
            "posts left with no topic tag (rule 6); add them to assigned_tags: %s" % sorted(untagged))
    return rows, post_tags


COLUMNS = ["type", "old_slug", "old_name", "posts", "new_tag", "rule", "redirect_to"]


def table_tsv(rows):
    lines = ["\t".join(COLUMNS)]
    for row in rows:
        lines.append("\t".join(str(row[c]) for c in COLUMNS))
    return "\n".join(lines) + "\n"


def read_table(text):
    lines = text.rstrip("\n").split("\n")
    header = lines[0].split("\t")
    return [dict(zip(header, line.split("\t"))) for line in lines[1:]]
