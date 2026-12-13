"""The decided rules for this one migration, as data.

Everything here is either public already (slugs, term names, hosts) or a bare
list of file names. The reasons behind the media lists are recorded privately
with the export and do not belong in this repository.

Tests build their own Rules so no test depends on the real site.
"""
from dataclasses import dataclass, field


@dataclass
class Rules:
    # Hosts of the old site. Links to them become root-relative.
    old_hosts: frozenset = frozenset()
    # Published posts that do not migrate.
    excluded_slugs: frozenset = frozenset()
    # Email-tracking redirect hosts whose links are decoded to their target.
    tracking_hosts: frozenset = frozenset()
    # Query parameters the tracker added to the target URL.
    tracking_params: frozenset = frozenset({"__s"})

    # Media, as paths under uploads/ (originals; their size variants follow).
    media_drop: frozenset = frozenset()
    media_override: frozenset = frozenset()
    media_strip_metadata: frozenset = frozenset()
    # External image URL -> path under uploads/ where its local copy is served.
    hotlinked: dict = field(default_factory=dict)
    # Gist id -> {"owner", "file", "mode": "inline"|"link", "lang"}.
    gists: dict = field(default_factory=dict)

    # External http:// links whose https:// form answered 200 when probed
    # (probe_https.py). Only these are upgraded; the rest stay as written.
    https_upgrades: frozenset = frozenset()

    # GitHub account rename: links to old_owner/<repo> point at new_owner/<repo>
    # for the repositories checked to exist there. Others are left and listed.
    github_old_owner: str = ""
    github_new_owner: str = ""
    github_repos: frozenset = frozenset()

    # Tags (rules of the content-model decision).
    kind_categories: frozenset = frozenset()   # describe the kind of post: dropped
    tag_folds: dict = field(default_factory=dict)        # duplicate slug -> surviving slug
    assigned_tags: dict = field(default_factory=dict)    # post slug -> tags, for posts left with none

    # Classes that replace inline styles (the theme's CSS must define them).
    class_red: str = "text-red"
    class_underline: str = "underline"

    def gist_url(self, gist_id):
        return "https://gist.github.com/%s/%s" % (self.gists[gist_id]["owner"], gist_id)

    def gist_link_text(self, gist_id):
        return "%s on GitHub Gist" % self.gists[gist_id]["file"]


def youtube_watch_url(video_id):
    """The plain link that replaces a YouTube iframe; also its link text."""
    return "https://www.youtube.com/watch?v=" + video_id


DEFAULT = Rules(
    old_hosts=frozenset({"consentfactory.com", "www.consentfactory.com"}),
    excluded_slugs=frozenset({"move-to-commitconfirm-com"}),
    tracking_hosts=frozenset({"t.dripemail2.com"}),
    media_drop=frozenset({"2017/10/kool-aid_featured1.jpg"}),
    media_override=frozenset({
        "2016/10/audiocodesM1K_noRTPOut.png",
        "2020/06/uncovered_shot_ex2200.png",
        "2022/07/jimmyScreenShot-2022-07-15-at-10.54.42.png",
    }),
    media_strip_metadata=frozenset({"2018/11/Junos_sw_logo.jpg"}),
    hotlinked={
        "http://i.cdn.turner.com/asfix/repository//8a250aae2886f3560128880fe6b60006/"
        "thumbnail_6016444112737099300.jpg": "2016/03/thumbnail_6016444112737099300.jpg",
    },
    gists={
        "dcac2dc48b1deeeb2636b63e3b95b57d": {
            "owner": "commitconfirm", "file": "netmiko_threading_queuing.py",
            "mode": "inline", "lang": "python",
        },
        "85872fc83453d1735b15aed3e47a9763": {
            "owner": "commitconfirm", "file": "ttp_asa_template.txt",
            "mode": "link", "lang": "",
        },
    },
    # Probed 2026-12-13 with probe_https.py: 14 of 26 links answered 200.
    https_upgrades=frozenset({
        "http://freakonomics.com/2014/06/05/failure-is-your-friend-a-new-freakonomics-radio-podcast/",
        "http://lmgtfy.com/?q=iis+arr+reverse+proxy+how+to",
        "http://manpages.ubuntu.com/manpages/bionic/man1/dpkg-buildpackage.1.html",
        "http://sccmentor.com/2014/09/06/installing-a-remote-software-update-point-on-sccm-2012-r2/",
        "http://technet.microsoft.com/en-us/library/cc424952(v=office.15).aspx",
        "http://technet.microsoft.com/en-us/library/ff607534(v=office.15).aspx",
        "http://technet.microsoft.com/en-us/library/gg398194.aspx",
        "http://technet.microsoft.com/en-us/library/gg398682.aspx",
        "http://toddklindt.com/blog/default.aspx",
        "http://www.amazon.com/Professional-SharePoint-Administration-Shane-Young/dp/1118495810",
        "http://www.audiocodes.com/ip-phone-manager",
        "http://www.haproxy.org/",
        "http://www.linuxfromscratch.org/blfs/view/svn/basicnet/wireshark.html",
        "http://www.tech-coffee.net/replica-is-inconsistent-in-dpm-2012r2/",
    }),
    github_old_owner="consentfactory",
    github_new_owner="commitconfirm",
    # Each checked with `gh api repos/commitconfirm/<repo>` on 2026-12-13.
    github_repos=frozenset({"consentFactory", "knowledgebase", "pyribbon", "scripts", "ztpgenerator"}),
    kind_categories=frozenset({
        "quick-thoughts", "quickie", "miscellaneous", "what-i-learned", "skills",
    }),
    # DRAFT, for the owner to review in the tag mapping table.
    tag_folds={
        "lync": "skype-for-business",
        "lync-skype-for-business": "skype-for-business",
        "configmgr": "sccm",
        "system-center-configuration-manager": "sccm",
        "vlans": "vlan",
        "errors": "error",
        "arr": "iis-arr",
        "skills-2": "skills",
        "misc": "miscellaneous",
    },
    # The one post about the blog itself, whose only terms are dropped ones.
    assigned_tags={"filler": ["meta"]},
)
