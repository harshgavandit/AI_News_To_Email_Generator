"""Reviewed feed registry. Do not make arbitrary server-side URL fetches."""
from dataclasses import dataclass
import json
from pathlib import Path
import re
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Source:
    id: str
    group: str
    label: str
    kind: str
    url: str
    hosts: tuple[str, ...]
    enabled: bool = True
    topic: str = "ai"
    coverage: str = "publisher"
    region: str = "Global"
    tech_only: bool = False
    language: str = "en"
    article_paths: tuple[str, ...] = ()
    excluded_paths: tuple[str, ...] = ()
    integration: str = "rss"
    author_name: str = ""
    author_url: str = ""
    sitemap_paths: tuple[str, ...] = ()
    format: str = ""
    refresh_minutes: int = 0
    collection: str = ""
    reviewed_at: str = ""
    publisher_group: str = ""
    pause_reason: str = ""
    headline_only: bool = False
    require_english: bool = False

    @property
    def content_format(self):
        return self.format or ("video" if self.kind == "video" else "podcast" if self.kind == "podcast" else
            "paper" if self.coverage in {"journal", "preprint"} else "release" if self.coverage == "release" else
            "news" if self.kind == "news" else "blog")

    @property
    def poll_minutes(self):
        return self.refresh_minutes or (5 if self.coverage in {"advisory", "status"} else 10 if self.coverage == "reporting" else
            60 if self.content_format in {"paper", "release", "podcast", "newsletter"} else 30)

    @property
    def publisher_family(self):
        if self.publisher_group:
            return self.publisher_group
        if self.group in {"medium", "dev", "hashnode", "youtube", "github-releases", "crossref"}:
            return self.group
        for name, domains in (("google", ("google.com", "googleblog.com", "research.google", "deepmind.google", "projectzero.google", "android.com")),
                              ("microsoft", ("microsoft.com", "visualstudio.com")),
                              ("amazon", ("amazon.com",)), ("nvidia", ("nvidia.com",)),
                              ("meta", ("fb.com",))):
            if any(host == domain or host.endswith("." + domain) for host in self.hosts for domain in domains):
                return name
        return self.group

    def public(self):
        return {
            "id": self.id,
            "source": self.group,
            "label": self.label,
            "kind": self.kind,
            "feed_url": self.url,
            "enabled": self.enabled,
            "topic": self.topic,
            "coverage": self.coverage,
            "region": self.region,
            "language": self.language,
            "integration": self.integration,
            "reading_policy": "headline_only" if self.headline_only else "excerpt",
            "author_name": self.author_name,
            "author_url": self.author_url,
            "format": self.content_format,
            "refresh_minutes": self.poll_minutes,
            "collection": self.collection or self.topic,
            "reviewed_at": self.reviewed_at or None,
            "publisher_family": self.publisher_family,
            **({"pause_reason": self.pause_reason} if self.pause_reason else {}),
        }


def youtube(slug, name, channel):
    return Source(
        slug,
        "youtube",
        name,
        "video",
        f"https://www.youtube.com/feeds/videos.xml?channel_id={channel}",
        ("youtube.com", "youtu.be"),
        topic="video",
        coverage="reporting",
    )


def reporting(slug, name, url, *hosts, region="Global", topic="industry", tech_only=False,
              language="en", article_paths=(), excluded_paths=()):
    return Source(
        slug, slug, name, "news", url, hosts, topic=topic, coverage="reporting", region=region,
        tech_only=tech_only, language=language, article_paths=article_paths, excluded_paths=excluded_paths,
    )


def advisory(slug, name, url, *hosts, region):
    return Source(slug, slug, name, "news", url, hosts, topic="security", coverage="advisory", region=region)


def status(slug, name, url, *hosts):
    return Source(slug, slug, name, "status", url, hosts, topic="outages", coverage="status")


def releases(slug, name, url, host, *, article_paths=()):
    return Source(slug, slug, name, "engineering", url, (host,), topic="software", coverage="release",
                  article_paths=article_paths)


def article_feed(slug, name, url, *hosts, group=None, topic="software", author_name="", author_url="",
                 region="Global", language="en", require_english=False):
    if group == "medium":
        hosts = ("medium.com", *hosts)
    return Source(slug, group or slug, name, "engineering", url, hosts, topic=topic, coverage="article",
                  author_name=author_name, author_url=author_url, region=region, language=language,
                  require_english=require_english)


# Global Multi-Category Feed Matrix
DEFAULT_SOURCES = (
    # 1. AI & Frontier Labs
    Source("openai-news", "openai", "OpenAI News", "news", "https://openai.com/news/rss.xml", ("openai.com",)),
    *(Source(f"anthropic-{part}", "anthropic", f"Anthropic {part.title()}", kind,
             f"https://raw.githubusercontent.com/Olshansk/rss-feeds/main/feeds/feed_anthropic_{part}.xml",
             ("anthropic.com",)) for part, kind in (("news", "news"), ("research", "research"), ("engineering", "engineering"))),
    Source("google-deepmind", "google-deepmind", "Google DeepMind", "research", "https://deepmind.google/blog/rss.xml", ("deepmind.google", "blog.google")),
    Source("google-research", "google-research", "Google Research", "research", "https://research.google/blog/rss/", ("research.google", "research.google.com")),
    Source("meta-ai", "meta-ai", "Meta AI Engineering", "research", "https://engineering.fb.com/category/ai-research/feed/", ("engineering.fb.com",)),
    Source("meta-engineering", "meta", "Engineering at Meta", "engineering", "https://engineering.fb.com/feed/",
           ("engineering.fb.com",), topic="software", require_english=True),
    Source("hugging-face", "hugging-face", "Hugging Face Blog", "engineering", "https://huggingface.co/blog/feed.xml", ("huggingface.co",)),
    Source("arxiv-ai", "arxiv-ai", "arXiv AI", "research", "https://rss.arxiv.org/rss/cs.AI", ("arxiv.org",),
           topic="research", coverage="preprint"),
    Source("microsoft-research", "microsoft-research", "Microsoft Research", "research", "https://www.microsoft.com/en-us/research/feed/", ("microsoft.com",)),
    Source("aws-ml", "aws-ml", "AWS Machine Learning", "engineering", "https://aws.amazon.com/blogs/machine-learning/feed/", ("aws.amazon.com",)),
    Source("langchain", "langchain", "LangChain Blog", "engineering", "https://www.langchain.com/blog/rss.xml", ("langchain.com", "blog.langchain.com")),
    Source("simon-willison", "simon-willison", "Simon Willison", "engineering", "https://simonwillison.net/atom/everything/", ("simonwillison.net",)),

    # 2. Global Tech & Industry
    reporting("techcrunch", "TechCrunch", "https://techcrunch.com/feed/", "techcrunch.com", topic="startups"),
    reporting("y-combinator", "Y Combinator Blog", "https://www.ycombinator.com/blog/rss/", "ycombinator.com", "www.ycombinator.com", topic="startups"),
    reporting("the-verge", "The Verge", "https://www.theverge.com/rss/index.xml", "theverge.com", topic="bigtech"),
    reporting("ars-technica", "Ars Technica", "https://feeds.arstechnica.com/arstechnica/index", "arstechnica.com", topic="software"),
    reporting("wired", "WIRED", "https://www.wired.com/feed/rss", "wired.com", topic="industry"),
    reporting("mit-tech-review", "MIT Technology Review", "https://www.technologyreview.com/feed/", "technologyreview.com", topic="ai"),
    reporting("bbc-tech", "BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml", "bbc.com", "bbc.co.uk"),
    reporting("guardian-tech", "The Guardian Technology", "https://www.theguardian.com/technology/rss", "theguardian.com"),
    reporting("cbs-tech", "CBS News Technology", "https://www.cbsnews.com/latest/rss/technology", "cbsnews.com"),
    reporting("cnbc-tech", "CNBC Technology", "https://www.cnbc.com/id/19854910/device/rss/rss.html", "cnbc.com", tech_only=True),
    reporting("axios-tech", "Axios Technology Coverage", "https://api.axios.com/feed/", "axios.com", tech_only=True),
    reporting("the-register", "The Register",
              "https://api.theregister.com/api/v1/article?orderBy=published&site_id=2&remapper=rss&content=node",
              "theregister.com"),
    reporting("ieee-spectrum", "IEEE Spectrum Computing", "https://spectrum.ieee.org/feeds/topic/computing.rss",
              "spectrum.ieee.org"),
    Source("apple-newsroom", "apple-newsroom", "Apple Newsroom", "news", "https://www.apple.com/newsroom/rss-feed.rss",
           ("apple.com",), topic="bigtech"),
    Source("microsoft-source", "microsoft-source", "Microsoft Source", "news", "https://news.microsoft.com/source/feed/",
           ("news.microsoft.com", "blogs.microsoft.com", "commandline.microsoft.com", "news.xbox.com"), topic="bigtech"),
    Source("google-keyword", "google-keyword", "Google The Keyword", "news", "https://blog.google/rss/", ("blog.google",),
           topic="bigtech"),
    reporting("platformer", "Platformer", "https://www.platformer.news/rss/", "platformer.news", "www.platformer.news",
              topic="bigtech"),

    # 3. World & Regional Tech
    reporting("rest-of-world", "Rest of World", "https://restofworld.org/feed/latest/", "restofworld.org", region="Global", topic="industry"),
    reporting("sifted", "Sifted", "https://sifted.eu/feed", "sifted.eu", region="EU", topic="startups"),
    Source("hacker-news", "hacker-news", "Hacker News", "news", "https://hacker-news.firebaseio.com/v0/topstories.json",
           ("news.ycombinator.com",), topic="software", coverage="discussion", integration="hacker-news-api"),
    reporting("techcabal", "TechCabal", "https://techcabal.com/feed/", "techcabal.com", region="Africa", topic="startups"),
    Source("govtech-singapore", "govtech-singapore", "GovTech Singapore", "news",
           "https://www.tech.gov.sg/media/rss.xml", ("tech.gov.sg",), topic="industry", region="APAC",
           refresh_minutes=60, reviewed_at="2026-11-18"),
    reporting("scmp-tech", "SCMP Technology", "https://www.scmp.com/rss/36/feed", "scmp.com", region="Asia",
              article_paths=("/tech/",)),
    reporting("latamlist", "LatamList", "https://latamlist.com/feed/", "latamlist.com", region="Latin America", topic="startups"),
    reporting("tecnoblog", "Tecnoblog", "https://tecnoblog.net/feed/", "tecnoblog.net", region="Latin America",
              language="pt-BR", excluded_paths=("/achados/",)),
    reporting("betakit", "BetaKit", "https://betakit.com/feed/", "betakit.com", region="North America", topic="startups"),
    reporting("itweb", "ITWeb", "https://www.itweb.co.za/rss", "itweb.co.za", region="Africa"),
    reporting("inc42", "Inc42", "https://inc42.com/feed/", "inc42.com", region="India", topic="startups"),
    reporting("itnews-au", "iTnews", "https://www.itnews.com.au/RSS/rss.ashx", "itnews.com.au", region="APAC"),
    reporting("e27", "e27", "https://e27.co/index_wp.php/feed/", "e27.co", region="APAC", topic="startups"),
    reporting("tnglobal", "TNGlobal", "https://technode.global/feed/", "technode.global", region="APAC"),
    reporting("korea-times-tech", "The Korea Times Technology", "https://feed.koreatimes.co.kr/k/business.xml",
              "koreatimes.co.kr", region="Asia", tech_only=True),
    reporting("etnews-tech", "ETNews Technology", "https://rss.etnews.com/03.xml", "etnews.com",
              region="Asia", language="ko"),
    reporting("japan-today-tech", "Japan Today Technology", "https://japantoday.com/category/tech/feed",
              "japantoday.com", region="Asia"),
    reporting("reseller-nz", "Reseller News New Zealand", "https://www.reseller.co.nz/feed/", "reseller.co.nz", region="APAC"),
    reporting("heise-online", "heise online", "https://www.heise.de/rss/heise-atom.xml", "heise.de",
              region="Europe", language="de", article_paths=("/news/",)),
    reporting("le-monde-pixels", "Le Monde Pixels", "https://www.lemonde.fr/pixels/rss_full.xml", "lemonde.fr",
              region="Europe", language="fr"),
    reporting("golem-de", "Golem.de", "https://rss.golem.de/rss.php?feed=RSS2.0", "golem.de",
              region="Europe", language="de"),
    reporting("itmedia-news", "ITmedia NEWS", "https://rss.itmedia.co.jp/rss/2.0/news_bursts.xml", "itmedia.co.jp",
              region="Asia", language="ja"),
    reporting("contxto", "Contxto", "https://contxto.com/en/feed/", "contxto.com",
              region="Latin America", topic="startups"),
    reporting("xataka-mx", "Xataka México", "https://www.xataka.com.mx/feedburner.xml", "xataka.com.mx",
              region="Latin America", language="es-MX", excluded_paths=("/seleccion/", "/cine-y-tv/", "/territorio-")),
    reporting("disrupt-africa", "Disrupt Africa", "https://disruptafrica.com/feed/", "disruptafrica.com",
              region="Africa", topic="startups"),
    reporting("techafrica-news", "TechAfrica News", "https://techafricanews.com/feed/", "techafricanews.com", region="Africa"),
    reporting("canaltech", "Canaltech", "https://canaltech.com.br/rss/", "canaltech.com.br",
              region="Latin America", language="pt-BR",
              article_paths=("/apps/", "/ciencia/", "/hardware/", "/inteligencia-artificial/", "/internet/",
                             "/mercado/", "/seguranca/", "/smartphone/", "/software/", "/tablet/", "/telecom/")),
    reporting("fayerwayer", "FayerWayer", "https://www.fayerwayer.com/arc/outboundfeeds/rss/?outputType=xml",
              "fayerwayer.com", region="Latin America", language="es-419",
              article_paths=("/ciencia/", "/internet/", "/moviles/", "/tecnologia/")),
    reporting("the-national-tech", "The National Technology",
              "https://www.thenationalnews.com/arc/outboundfeeds/rss/category/future/technology/?outputType=xml",
              "thenationalnews.com", region="Middle East & North Africa"),
    reporting("entarabi", "entARABI", "https://entarabi.com/en/feed/", "entarabi.com",
              region="Middle East & North Africa", topic="startups"),
    reporting("entarabi-ar", "entARABI (العربية)", "https://entarabi.com/feed/", "entarabi.com",
              region="Middle East & North Africa", topic="startups", language="ar", excluded_paths=("/en/",)),
    reporting("aitnews", "AITnews (البوابة التقنية)", "https://aitnews.com/feed/", "aitnews.com",
              region="Middle East & North Africa", language="ar"),
    reporting("technews-tw-chips", "TechNews 科技新報 — Semiconductors", "https://technews.tw/category/semiconductor/feed/",
              "technews.tw", region="Asia", topic="chips", language="zh-TW"),
    reporting("xataka-es", "Xataka España", "https://www.xataka.com/feedburner.xml", "xataka.com", region="Europe",
              language="es-ES", excluded_paths=("/seleccion/", "/magnet/", "/cine-y-tv/", "/ecologia-y-naturaleza/")),
    reporting("numerama", "Numerama", "https://www.numerama.com/feed/", "numerama.com", region="Europe", language="fr",
              article_paths=("/tech/", "/cyberguerre/", "/sciences/", "/vroom/")),
    reporting("tweakers", "Tweakers", "https://tweakers.net/feeds/nieuws.xml", "tweakers.net", region="Europe",
              language="nl", article_paths=("/nieuws/",)),
    reporting("thenextweb", "The Next Web", "https://thenextweb.com/feed", "thenextweb.com", "www.thenextweb.com",
              region="Europe", topic="startups"),
    reporting("crunchbase-news", "Crunchbase News", "https://news.crunchbase.com/feed/", "crunchbase.com", "news.crunchbase.com",
              topic="startups"),
    reporting("siliconangle", "SiliconANGLE", "https://siliconangle.com/feed/", "siliconangle.com", "www.siliconangle.com",
              topic="startups"),

    # 4. Engineering & Cloud
    # github.blog moved to blog.github.com (3 Dec 2026); feeds never follow a redirect to another host.
    Source("github-blog", "github-blog", "The GitHub Blog", "engineering", "https://blog.github.com/feed/",
           ("blog.github.com", "github.blog"), topic="software"),
    reporting("infoq", "InfoQ", "https://feed.infoq.com/", "infoq.com", topic="software"),
    Source("aws-news", "aws-news", "AWS News Blog", "engineering", "https://aws.amazon.com/blogs/aws/feed/", ("aws.amazon.com",), topic="software"),
    Source("cloudflare-blog", "cloudflare-blog", "Cloudflare Blog", "engineering", "https://blog.cloudflare.com/rss/", ("blog.cloudflare.com",), topic="software"),
    Source("stripe-engineering", "stripe", "Stripe Engineering", "engineering", "https://stripe.com/blog",
           ("stripe.com",), topic="software", coverage="article", language="en",
           article_paths=("/blog/",), integration="publisher-metadata", require_english=True,
           enabled=False, pause_reason="The blog listing stopped yielding complete article metadata on November 21, 2026 "
           "(metadata_incomplete). Stripe's official blog RSS remains active as a separate Stripe Engineering source."),
    Source("uber-engineering", "uber", "Uber Engineering", "engineering", "https://www.uber.com/us/en/blog/",
           ("uber.com", "www.uber.com"), topic="software", coverage="article", region="Global", tech_only=True,
           language="en", article_paths=("/us/en/blog/",), integration="publisher-metadata", require_english=True,
           enabled=False, pause_reason="The blog listing has not yielded complete article metadata in any check "
           "(metadata_incomplete). Paused until the listing or an official feed is reviewed."),
    article_feed("cncf-blog", "Cloud Native Computing Foundation", "https://www.cncf.io/blog/feed/", "cncf.io"),
    Source("vercel", "vercel", "Vercel Changelog", "engineering", "https://vercel.com/atom", ("vercel.com",), topic="software"),
    Source("kubernetes", "kubernetes", "Kubernetes Blog", "engineering", "https://kubernetes.io/feed.xml", ("kubernetes.io",), topic="software"),
    Source("postgresql", "postgresql", "PostgreSQL News", "engineering", "https://www.postgresql.org/news.rss", ("postgresql.org",), topic="software"),
    Source("docker-blog", "docker-blog", "Docker Blog", "engineering", "https://www.docker.com/blog/feed/",
           ("docker.com", "www.docker.com"), topic="software"),
    Source("golang-blog", "golang-blog", "The Go Blog", "engineering", "https://go.dev/blog/feed.atom",
           ("go.dev",), topic="software"),
    Source("rust-blog", "rust-blog", "Inside Rust", "engineering", "https://blog.rust-lang.org/feed.xml",
           ("blog.rust-lang.org",), topic="software"),
    Source("spotify-engineering", "spotify-engineering", "Spotify Engineering", "engineering",
           "https://engineering.atspotify.com/feed", ("engineering.atspotify.com",), topic="software"),
    Source("mozilla-hacks", "mozilla-hacks", "Mozilla Hacks", "engineering", "https://hacks.mozilla.org/feed/",
           ("hacks.mozilla.org",), topic="software"),
    Source("jetbrains-kotlin", "jetbrains-kotlin", "JetBrains Kotlin", "engineering", "https://blog.jetbrains.com/kotlin/feed/",
           ("blog.jetbrains.com",), topic="software", article_paths=("/kotlin/",)),
    Source("arxiv-se", "arxiv-se", "arXiv Software Engineering", "research", "https://rss.arxiv.org/rss/cs.SE",
           ("arxiv.org",), topic="software", coverage="preprint"),
    Source("nvidia", "nvidia", "NVIDIA Technical Blog", "engineering", "https://developer.nvidia.com/blog/feed/", ("developer.nvidia.com",), topic="chips"),
    Source("nvidia-newsroom", "nvidia", "NVIDIA Newsroom", "news", "https://nvidianews.nvidia.com/releases.xml", ("nvidianews.nvidia.com",), topic="chips"),
    Source("arm-newsroom", "arm-newsroom", "Arm Newsroom", "news", "https://newsroom.arm.com/feed", ("newsroom.arm.com",),
           topic="chips"),
    Source("amd-newsroom", "amd-newsroom", "AMD Newsroom", "news", "https://ir.amd.com/news-events/press-releases/rss",
           ("ir.amd.com",), topic="chips"),
    reporting("semi-engineering", "Semiconductor Engineering", "https://semiengineering.com/feed/",
              "semiengineering.com", "www.semiengineering.com", topic="chips"),
    reporting("extremetech", "ExtremeTech", "https://www.extremetech.com/feed", "extremetech.com", "www.extremetech.com",
              topic="chips"),
    reporting("phoronix", "Phoronix", "https://www.phoronix.com/rss.php", "phoronix.com", topic="software"),
    reporting("techpowerup", "TechPowerUp", "https://www.techpowerup.com/rss/news", "techpowerup.com", topic="chips"),
    Source("the-new-stack", "the-new-stack", "The New Stack", "engineering", "https://thenewstack.io/feed/", ("thenewstack.io",), topic="software"),
    Source("stackoverflow-blog", "stackoverflow-blog", "Stack Overflow Blog", "engineering", "https://stackoverflow.blog/feed/", ("stackoverflow.blog",), topic="software"),
    reporting("smashing-magazine", "Smashing Magazine", "https://www.smashingmagazine.com/feed/", "smashingmagazine.com",
              topic="software", region="Europe"),

    # Articles, tutorials, and practitioner write-ups
    article_feed("netflix-techblog", "Netflix TechBlog on Medium", "https://medium.com/feed/netflix-techblog",
                 "netflixtechblog.com", group="medium", author_name="Netflix Technology Blog",
                 author_url="https://medium.com/@NetflixTechBlog"),
    article_feed("airbnb-engineering", "Airbnb Engineering on Medium", "https://medium.com/feed/airbnb-engineering",
                 "airbnb.io", group="medium"),
    article_feed("razorpay-engineering", "Razorpay Engineering on Medium", "https://engineering.razorpay.com/feed",
                 "engineering.razorpay.com", group="medium", author_name="Razorpay Engineering", require_english=True),
    article_feed("medium-gordicaleksa", "Aleksa Gordić on Medium", "https://gordicaleksa.medium.com/feed",
                 "gordicaleksa.medium.com", group="medium", topic="ai", author_name="Aleksa Gordić",
                 author_url="https://gordicaleksa.medium.com/", language="en", require_english=True),
    article_feed("ux-collective", "UX Collective on Medium", "https://uxdesign.cc/feed", "uxdesign.cc", group="medium"),
    article_feed("medium-codex", "CodeX on Medium", "https://medium.com/feed/codex", group="medium"),
    article_feed("medium-proandroiddev", "ProAndroidDev on Medium", "https://medium.com/feed/proandroiddev",
                 "proandroiddev.com", group="medium"),
    article_feed("medium-level-up-coding", "Level Up Coding on Medium", "https://medium.com/feed/gitconnected",
                 "levelup.gitconnected.com", group="medium"),
    article_feed("medium-towards-ai", "Towards AI on Medium", "https://medium.com/feed/towards-artificial-intelligence",
                 "pub.towardsai.net", group="medium", topic="ai"),
    article_feed("medium-ai", "Medium Artificial Intelligence", "https://medium.com/feed/tag/artificial-intelligence",
                 group="medium", topic="ai"),
    article_feed("medium-programming", "Medium Programming", "https://medium.com/feed/tag/programming", group="medium"),
    article_feed("medium-cloud", "Medium Cloud Computing", "https://medium.com/feed/tag/cloud-computing", group="medium"),
    article_feed("medium-security", "Medium Cybersecurity", "https://medium.com/feed/tag/cybersecurity",
                 group="medium", topic="security"),
    article_feed("medium-open-source", "Medium Open Source", "https://medium.com/feed/tag/open-source", group="medium"),
    article_feed("medium-software-engineering", "Medium Software Engineering", "https://medium.com/feed/tag/software-engineering", group="medium"),
    article_feed("medium-system-design", "Medium System Design", "https://medium.com/feed/tag/system-design", group="medium"),
    article_feed("medium-data-engineering", "Medium Data Engineering", "https://medium.com/feed/tag/data-engineering", group="medium"),
    article_feed("medium-devops", "Medium DevOps", "https://medium.com/feed/tag/devops", group="medium"),
    article_feed("medium-machine-learning", "Medium Machine Learning", "https://medium.com/feed/tag/machine-learning", group="medium", topic="ai"),
    Source("dev-community", "dev", "DEV Community", "engineering", "https://dev.to/api/articles?per_page=80",
           ("dev.to",), topic="software", coverage="article", integration="dev-api"),
    Source("dev-latest", "dev", "DEV Community Latest", "engineering", "https://dev.to/api/articles/latest?per_page=60",
           ("dev.to",), topic="software", coverage="article", integration="dev-api"),
    article_feed("dev-architecture", "DEV Community Architecture", "https://dev.to/feed/tag/architecture", "dev.to", group="dev"),
    article_feed("dev-security", "DEV Community Security", "https://dev.to/feed/tag/security", "dev.to", group="dev", topic="security"),
    Source("hashnode-discover", "hashnode", "Hashnode Global Technology Feed", "engineering", "https://gql-beta.hashnode.com/",
           ("hashnode.com", "hashnode.dev"), enabled=False, topic="software", coverage="article",
           integration="hashnode-api", language="und",
           pause_reason="Hashnode retired free GraphQL access. Its public Community Publication RSS remains active."),
    article_feed("hashnode", "Hashnode Community Publication", "https://townhall.hashnode.com/rss.xml", "townhall.hashnode.com", group="hashnode", topic="software"),
    article_feed("freecodecamp", "freeCodeCamp", "https://www.freecodecamp.org/news/rss/", "freecodecamp.org"),
    article_feed("towards-data-science", "Towards Data Science", "https://towardsdatascience.com/feed/", "towardsdatascience.com", topic="ai"),
    article_feed("martin-fowler", "Martin Fowler", "https://martinfowler.com/feed.atom", "martinfowler.com"),
    article_feed("zenn", "Zenn", "https://zenn.dev/feed", "zenn.dev", region="Asia-Pacific", language="ja"),
    article_feed("linuxfr", "LinuxFr", "https://linuxfr.org/news.atom", "linuxfr.org", region="Europe", language="fr"),
    reporting("medianama", "MediaNama", "https://www.medianama.com/feed/", "medianama.com",
              region="Asia-Pacific"),
    reporting("manual-do-usuario", "Manual do Usuário", "https://manualdousuario.net/feed/", "manualdousuario.net",
              region="Latin America", language="pt-BR"),
    article_feed("kubernetes-zh", "Kubernetes Blog (Chinese)", "https://kubernetes.io/zh-cn/feed.xml",
                 "kubernetes.io", language="zh-CN"),

    # Official change logs and project release notes
    releases("github-changelog", "GitHub Changelog", "https://blog.github.com/changelog/feed/", "blog.github.com",
             article_paths=("/changelog/",)),
    releases("node-releases", "Node.js Releases", "https://nodejs.org/en/feed/blog.xml", "nodejs.org",
             article_paths=("/en/blog/release/",)),
    releases("uv-releases", "uv Releases", "https://github.com/astral-sh/uv/releases.atom", "github.com",
             article_paths=("/astral-sh/uv/releases/tag/",)),
    releases("rust-releases", "Rust Releases", "https://github.com/rust-lang/rust/releases.atom", "github.com",
             article_paths=("/rust-lang/rust/releases/tag/",)),
    releases("kubernetes-releases", "Kubernetes Releases", "https://github.com/kubernetes/kubernetes/releases.atom", "github.com",
             article_paths=("/kubernetes/kubernetes/releases/tag/",)),
    *(Source(ident, "github-releases", label, "engineering", f"https://github.com/{repo}/releases.atom",
             ("github.com",), topic=topic, coverage="release", article_paths=(f"/{repo}/releases/tag/",),
             publisher_group=publisher, reviewed_at="2026-11-18") for ident, label, repo, topic, publisher in (
                 ("release-mistral-vibe", "Mistral Vibe Releases", "mistralai/mistral-vibe", "ai", "mistral"),
                 ("release-pytorch-executorch", "ExecuTorch Releases", "pytorch/executorch", "ai", "pytorch"),
                 ("release-langflow", "Langflow Releases", "langflow-ai/langflow", "ai", "langflow"),
             )),
    Source("kubernetes-blog", "kubernetes-blog", "Kubernetes Blog", "engineering",
           "https://kubernetes.io/feed.xml", ("kubernetes.io",), topic="software", article_paths=("/blog/",)),
    Source("python-blog", "python-blog", "Python Insider", "engineering",
           "https://blog.python.org/feeds/posts/default", ("blog.python.org",), topic="software"),
    Source("go-blog", "go-blog", "The Go Blog", "engineering",
           "https://go.dev/blog/feed.atom", ("go.dev",), topic="software"),

    # Security advisories and independent cybersecurity reporting
    reporting("the-hacker-news", "The Hacker News", "https://feeds.feedburner.com/TheHackersNews",
              "thehackernews.com", "www.thehackernews.com", "feeds.feedburner.com", topic="security"),
    reporting("dark-reading", "Dark Reading", "https://www.darkreading.com/rss.xml",
              "darkreading.com", "www.darkreading.com", topic="security"),
    reporting("security-affairs", "Security Affairs", "https://securityaffairs.com/feed",
              "securityaffairs.com", "www.securityaffairs.com", topic="security", region="Europe"),
    reporting("bleepingcomputer", "BleepingComputer", "https://www.bleepingcomputer.com/feed/", "bleepingcomputer.com", topic="security"),
    reporting("securityweek", "SecurityWeek", "https://www.securityweek.com/feed/", "securityweek.com", topic="security"),
    reporting("the-record", "The Record", "https://therecord.media/feed", "therecord.media", topic="security"),
    reporting("krebs-on-security", "KrebsOnSecurity", "https://krebsonsecurity.com/feed/", "krebsonsecurity.com",
              topic="security", region="North America"),
    reporting("schneier", "Schneier on Security", "https://www.schneier.com/feed/atom/",
              "schneier.com", "www.schneier.com", topic="security", region="North America"),
    advisory("cisa-alerts", "CISA Alerts", "https://www.cisa.gov/cybersecurity-advisories/alerts.xml", "cisa.gov",
             region="North America"),
    advisory("cert-eu", "CERT-EU Advisories", "https://cert.europa.eu/publications/security-advisories-rss", "cert.europa.eu",
             region="Europe"),
    Source("jpcert-alerts", "jpcert-alerts", "JPCERT/CC Alerts", "news", "https://www.jpcert.or.jp/english/rss/jpcert-en.rdf",
           ("jpcert.or.jp",), topic="security", coverage="advisory", region="Asia", article_paths=("/english/at/",)),
    Source("kubernetes-advisories", "kubernetes-advisories", "Kubernetes Security Advisories", "news",
           "https://kubernetes.io/docs/reference/issues-security/official-cve-feed/feed.xml", ("github.com",),
           topic="security", coverage="advisory", article_paths=("/kubernetes/kubernetes/issues/",)),
    Source("arxiv-crypto", "arxiv-crypto", "arXiv Cryptography & Security", "research",
           "https://rss.arxiv.org/rss/cs.CR", ("arxiv.org",), topic="security", coverage="preprint"),

    # Research publications and research news
    Source("nature-computing", "nature-computing", "Nature Portfolio Computer Science", "research",
           "https://www.nature.com/subjects/computer-science.rss", ("nature.com",), topic="research"),
    Source("nature-machine-intelligence", "nature-machine-intelligence", "Nature Machine Intelligence", "research",
           "https://www.nature.com/natmachintell.rss", ("nature.com",), topic="research", coverage="journal",
           article_paths=("/articles/",)),
    Source("science-robotics", "science-robotics", "Science Robotics", "research",
           "https://www.science.org/action/showFeed?type=etoc&feed=rss&jc=scirobotics", ("science.org",),
           topic="research", coverage="journal", article_paths=("/doi/",)),
    Source("joss", "joss", "Journal of Open Source Software", "research", "https://joss.theoj.org/papers.atom",
           ("joss.theoj.org",), topic="research", coverage="journal", article_paths=("/papers/",)),
    Source("arxiv-programming", "arxiv-programming", "arXiv Programming Languages", "research",
           "https://rss.arxiv.org/rss/cs.PL", ("arxiv.org",), topic="software", coverage="preprint"),
    Source("arxiv-distributed", "arxiv-distributed", "arXiv Distributed Computing", "research",
           "https://rss.arxiv.org/rss/cs.DC", ("arxiv.org",), topic="software", coverage="preprint"),
    Source("arxiv-hardware", "arxiv-hardware", "arXiv Hardware Architecture", "research",
           "https://rss.arxiv.org/rss/cs.AR", ("arxiv.org",), topic="chips", coverage="preprint"),
    Source("mit-robotics", "mit-robotics", "MIT News Robotics", "research", "https://news.mit.edu/topic/mitrobotics-rss.xml",
           ("news.mit.edu",), topic="research"),
    Source("open-robotics-discourse", "open-robotics-discourse", "Open Robotics Discourse", "engineering",
           "https://discourse.openrobotics.org/latest.rss", ("discourse.openrobotics.org",), topic="chips",
           coverage="discussion", article_paths=("/t/",), refresh_minutes=60, reviewed_at="2026-11-18"),
    reporting("quanta-computing", "Quanta Magazine Computer Science", "https://www.quantamagazine.org/computer-science/feed/",
              "quantamagazine.org", topic="research"),
    reporting("stat-health-tech", "STAT Health Tech", "https://www.statnews.com/category/health-tech/feed/", "statnews.com",
              region="North America"),
    Source("w3c-news", "w3c-news", "W3C News", "engineering", "https://www.w3.org/news/feed/", ("w3.org",),
           topic="software", article_paths=("/news/",)),

    # 5. Creator & Video Insights
    youtube("matthew-berman", "Matthew Berman", "UCawZsQWqfGSbCI5yjkdVkTA"),
    youtube("ai-engineer", "AI Engineer", "UCLKPca3kwwd-B59HNr-_lvA"),
    youtube("karpathy", "Andrej Karpathy", "UCXUPKJO5MZQN11PqgIvyuvQ"),
    youtube("two-minute-papers", "Two Minute Papers", "UCbfYPyITQ-7l4upoX8nvctg"),
    youtube("hugging-face-video", "Hugging Face on YouTube", "UCHlNU7kIZhRgSbhHvFoy72w"),

    # Cloud & Outage Monitors
    status("azure-status", "Microsoft Azure Status", "https://rssfeed.azure.status.microsoft/en-us/status/feed/", "azure.status.microsoft", "status.azure.com", "rssfeed.azure.status.microsoft"),
    status("google-cloud-status", "Google Cloud Status", "https://status.cloud.google.com/feed.atom", "status.cloud.google.com"),
    status("cloudflare-status", "Cloudflare Status", "https://www.cloudflarestatus.com/api/v3/incidents.rss", "cloudflarestatus.com"),
    status("github-status", "GitHub Status", "https://www.githubstatus.com/history.rss", "githubstatus.com"),
    # Section feeds retain stories after high-volume home feeds rotate them out.
    *(Source(f"techcrunch-{section}", "techcrunch", f"TechCrunch {section.title()}", "news",
             f"https://techcrunch.com/category/{section}/feed/", ("techcrunch.com",),
             topic=topic, coverage="reporting") for section, topic in (
                 ("startups", "startups"), ("security", "security"), ("hardware", "chips"),
                 ("artificial-intelligence", "ai"), ("enterprise", "software"))),
    Source("venturebeat", "venturebeat", "VentureBeat", "news", "https://venturebeat.com/feed/",
           ("venturebeat.com",), enabled=False, coverage="reporting",
           pause_reason="The RSS endpoint repeatedly returned HTTP 429. Paused pending a supported feed access path."),
    Source("venturebeat-news-index", "venturebeat", "VentureBeat News Index", "news",
           "https://venturebeat.com/news-sitemap.xml", ("venturebeat.com",), coverage="reporting",
           integration="news-sitemap", enabled=False,
           pause_reason="The news sitemap also returned HTTP 429 and shares the RSS endpoint's rate-limited host."),
    Source("bbc-news-index", "bbc-tech", "BBC News Technology Discovery", "news",
           "https://www.bbc.com/sitemaps/https-index-com-news.xml", ("bbc.com", "bbc.co.uk"),
           coverage="reporting", tech_only=True, integration="news-sitemap",
           sitemap_paths=tuple(f"/sitemaps/https-sitemap-com-news-{n}.xml" for n in (1, 2, 3))),
    Source("moneycontrol-tech", "moneycontrol", "Moneycontrol Technology", "news",
           "https://www.moneycontrol.com/rss/technology.xml", ("moneycontrol.com",),
           coverage="reporting", region="India"),
    Source("moneycontrol-it", "moneycontrol", "Moneycontrol IT Industry", "news",
           "https://www.moneycontrol.com/news/business/information-technology/", ("moneycontrol.com",),
           coverage="reporting", region="India", integration="publisher-metadata",
           article_paths=("/news/business/information-technology/",), enabled=False,
           pause_reason="The section lacks reliable article metadata. Moneycontrol's technology RSS and news sitemap remain active."),
    Source("moneycontrol-news-index", "moneycontrol", "Moneycontrol Technology Discovery", "news",
           "https://www.moneycontrol.com/news/news-sitemap.xml", ("moneycontrol.com",),
           coverage="reporting", region="India", tech_only=True, integration="news-sitemap"),
    Source("google-threat-intelligence", "google-security", "Google Threat Intelligence", "research",
           "https://feeds.feedburner.com/threatintelligence/pvexyqv7v0v", ("cloud.google.com",),
           topic="security", coverage="advisory"),
    Source("google-security", "google-security", "Google Security Blog", "engineering",
           "https://feeds.feedburner.com/GoogleOnlineSecurityBlog", ("security.googleblog.com", "blog.google"),
           topic="security", coverage="publisher"),
    Source("microsoft-security", "microsoft-security", "Microsoft Security", "research",
           "https://www.microsoft.com/en-us/security/blog/feed/", ("microsoft.com",),
           topic="security", coverage="advisory"),
    Source("aws-security", "aws-security", "AWS Security", "engineering",
           "https://aws.amazon.com/blogs/security/feed/", ("aws.amazon.com",), topic="security"),
    Source("cisco-talos", "cisco-talos", "Cisco Talos Intelligence", "research",
           "https://blog.talosintelligence.com/rss/", ("blog.talosintelligence.com",), topic="security",
           coverage="advisory"),
    Source("sentinel-labs", "sentinel-labs", "SentinelLABS", "research",
           "https://www.sentinelone.com/labs/feed/", ("sentinelone.com",), topic="security", coverage="advisory"),
    Source("unit42", "unit42", "Palo Alto Networks Unit 42", "research",
           "https://unit42.paloaltonetworks.com/feed/", ("unit42.paloaltonetworks.com",),
           topic="security", coverage="advisory"),
    Source("welivesecurity", "welivesecurity", "ESET WeLiveSecurity", "research",
           "https://www.welivesecurity.com/en/rss/feed/", ("welivesecurity.com",),
           topic="security", coverage="advisory", region="Europe"),
    advisory("ncsc-uk", "UK NCSC Reports", "https://www.ncsc.gov.uk/api/1/services/v1/report-rss-feed.xml",
             "ncsc.gov.uk", region="Europe"),
    reporting("toms-hardware", "Tom's Hardware", "https://www.tomshardware.com/feeds.xml",
              "tomshardware.com", topic="chips"),
    Source("mit-ai", "mit-ai", "MIT News Artificial Intelligence", "research",
           "https://news.mit.edu/rss/topic/artificial-intelligence2", ("news.mit.edu",), topic="research"),
    Source("ieee-robotics", "ieee-spectrum", "IEEE Spectrum Robotics", "news",
           "https://spectrum.ieee.org/feeds/topic/robotics.rss", ("spectrum.ieee.org",),
           topic="chips", coverage="reporting"),

)

# Reviewed reporting and first-party announcements fill market, product and regional gaps.
DEFAULT_SOURCES += (
    Source("korea-joongang-news", "korea-joongang", "Korea JoongAng Daily Technology Discovery", "news",
           "https://www.koreajoongangdaily.com/tag/korea/business/lifestyle/entertainment/sports/opinion/world/?lab_viewport=newssitemap",
           ("koreajoongangdaily.com",), topic="bigtech", coverage="reporting", region="Asia", tech_only=True,
           integration="news-sitemap", refresh_minutes=5),
    Source("ctech-news", "ctech", "CTech by Calcalist", "news", "https://www.calcalistech.com/ctechnews",
           ("calcalistech.com",), topic="startups", coverage="reporting", region="Middle East", tech_only=True,
           integration="publisher-metadata", article_paths=("/ctechnews/article/",), refresh_minutes=15),
    Source("claude-platform-notes", "anthropic", "Claude Platform Release Notes", "engineering",
           "https://platform.claude.com/docs/en/release-notes/overview.md", ("platform.claude.com",),
           topic="ai", coverage="release", integration="release-notes", refresh_minutes=10),
    reporting("9to5google", "9to5Google", "https://9to5google.com/feed/", "9to5google.com", topic="bigtech"),
    reporting("9to5mac", "9to5Mac", "https://9to5mac.com/feed/", "9to5mac.com", topic="bigtech"),
    reporting("theprint-tech", "ThePrint Technology", "https://theprint.in/category/tech/feed/", "theprint.in", region="India"),
    reporting("ft-technology", "Financial Times Technology", "https://www.ft.com/technology?format=rss", "ft.com", topic="bigtech"),
    reporting("wsj-technology", "The Wall Street Journal Technology", "https://feeds.content.dowjones.io/public/rss/RSSWSJD", "wsj.com", topic="bigtech"),
    Source("wsj-business", "wsj-technology", "The Wall Street Journal Business", "news",
           "https://feeds.content.dowjones.io/public/rss/WSJcomUSBusiness", ("wsj.com",), coverage="reporting", topic="bigtech", tech_only=True),
    Source("cnbc-investing", "cnbc-tech", "CNBC Investing", "news", "https://www.cnbc.com/id/15839069/device/rss/rss.html",
           ("cnbc.com",), topic="bigtech", coverage="reporting", tech_only=True),
    Source("cnbc-markets", "cnbc-tech", "CNBC Markets", "news", "https://www.cnbc.com/id/100003114/device/rss/rss.html",
           ("cnbc.com",), topic="bigtech", coverage="reporting", tech_only=True),
    Source("scmp-business", "scmp-tech", "SCMP Business", "news", "https://www.scmp.com/rss/92/feed/",
           ("scmp.com",), coverage="reporting", topic="bigtech", region="Asia", tech_only=True),
    reporting("globes-tech-business", "Globes Technology & Business", "https://en.globes.co.il/webservice/rss/rssfeeder.asmx/FeederNode?iID=942",
              "en.globes.co.il", region="Middle East", tech_only=True),
    Source("mongodb-blog", "mongodb", "MongoDB Company & Engineering Blog", "engineering", "https://www.mongodb.com/blog/rss",
           ("mongodb.com",), topic="software", refresh_minutes=15),
    Source("microsoft-official-blog", "microsoft", "Microsoft Official Blog", "news", "https://blogs.microsoft.com/feed/",
           ("blogs.microsoft.com", "news.microsoft.com"), topic="bigtech", refresh_minutes=10),
    Source("google-gemini", "google-keyword", "Google Gemini Announcements", "news", "https://blog.google/products-and-platforms/products/gemini/rss/",
           ("blog.google",), topic="ai", refresh_minutes=10),
    Source("qwen-official", "qwen", "Qwen Official Research & Releases", "news", "https://qwenlm.github.io/blog/index.xml",
           ("qwenlm.github.io", "qwen.ai"), topic="ai", refresh_minutes=15),
    Source("prnewswire-technology", "prnewswire-technology", "PR Newswire Technology Announcements", "news",
           "https://www.prnewswire.com/rss/business-technology-latest-news/business-technology-latest-news-list.rss",
           ("prnewswire.com",), topic="industry", coverage="publisher", language="und", refresh_minutes=10),
    Source("microsoft-video", "youtube", "Microsoft on YouTube", "video",
           "https://www.youtube.com/feeds/videos.xml?channel_id=UCFtEEv80fQVKkD4h1PF-Xqw",
           ("youtube.com", "youtu.be"), topic="bigtech", publisher_group="microsoft", refresh_minutes=10),
    Source("bloomberg-video", "youtube", "Bloomberg Television", "video",
           "https://www.youtube.com/feeds/videos.xml?channel_id=UCIALMKvObZNtJ6AmdCLP7Lg",
           ("youtube.com", "youtu.be"), coverage="reporting", topic="bigtech", tech_only=True, publisher_group="bloomberg", refresh_minutes=5),
    Source("reuters-video", "youtube", "Reuters on YouTube", "video",
           "https://www.youtube.com/feeds/videos.xml?channel_id=UChqUTb7kYRX8-EiaN3XFrSQ",
           ("youtube.com", "youtu.be"), coverage="reporting", topic="industry", tech_only=True, publisher_group="reuters", refresh_minutes=5),
    Source("cnbc-video", "youtube", "CNBC on YouTube", "video",
           "https://www.youtube.com/feeds/videos.xml?channel_id=UCvJJ_dzjViJCoLf5uKUTwoA",
           ("youtube.com", "youtu.be"), coverage="reporting", topic="bigtech", tech_only=True, publisher_group="cnbc-tech", refresh_minutes=10),
    Source("financial-times-video", "youtube", "Financial Times on YouTube", "video",
           "https://www.youtube.com/feeds/videos.xml?channel_id=UCoUxsWakJucWg46KW5RsvPw",
           ("youtube.com", "youtu.be"), coverage="reporting", topic="industry", tech_only=True, publisher_group="ft-technology", refresh_minutes=10),
)

def validate_source(source):
    from app.article_metadata import public_link
    endpoint = urlsplit(source.url)
    if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", source.id)
        or not public_link(source.url)
        or endpoint.scheme != "https" or not endpoint.hostname or "." not in endpoint.hostname
        or endpoint.username or endpoint.password or endpoint.port not in (None, 443)
        or not all(re.fullmatch(r"[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", host) for host in source.hosts)
        or not source.hosts or not source.label.strip()
        or source.kind not in {"news", "research", "engineering", "video", "podcast", "status"}
        or source.topic not in {"ai", "software", "startups", "security", "chips", "bigtech", "games", "research", "industry", "outages", "video"}
        or source.coverage not in {"reporting", "publisher", "article", "release", "advisory", "preprint", "journal", "discussion", "status"}
        or source.content_format not in {"news", "blog", "newsletter", "paper", "release", "video", "podcast"}
        or source.require_english and source.language.casefold().split("-", 1)[0] != "en"
        or source.refresh_minutes not in range(0, 1441) or 0 < source.refresh_minutes < 5
        or source.publisher_group and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", source.publisher_group)):
        raise ValueError(f"Invalid or duplicate reviewed source: {source.id}")
    return source


def load_source_pack(path):
    """Load reviewed configuration only. Importing a pack never fetches a URL."""
    records = json.loads(Path(path).read_text(encoding="utf-8"))
    # A sanity bound for a reviewed catalog, not a coverage target.
    if not isinstance(records, list) or len(records) > 3000:
        raise ValueError("A source pack must be a bounded list")
    result, ids, urls = [], set(), set()
    for row in records:
        source = Source(**{key: tuple(value) if key in {"hosts", "article_paths", "excluded_paths", "sitemap_paths"}
                          else value for key, value in row.items()})
        validate_source(source)
        if source.id in ids or source.url in urls:
            raise ValueError(f"Duplicate reviewed source: {source.id}")
        result.append(source)
        ids.add(source.id)
        urls.add(source.url)
    return tuple(result)


SOURCE_PACK = Path(__file__).with_name("source_catalog.json")
if SOURCE_PACK.exists():
    additions = load_source_pack(SOURCE_PACK)
    if {source.id for source in DEFAULT_SOURCES} & {source.id for source in additions}:
        raise ValueError("Source pack IDs overlap the core registry")
    DEFAULT_SOURCES += additions

# Public metadata providers use fixed, reviewed endpoints and publisher link hosts.
DEFAULT_SOURCES += (
    *(Source(f"fosdem-{year}", "fosdem", f"FOSDEM {year}", "video",
        f"https://archive.fosdem.org/{year}/schedule/xml", ("archive.fosdem.org",),
        topic="software", integration="fosdem-api", collection="Conference recordings")
      for year in (2025, 2026)),
    Source("ietf-drafts", "ietf", "IETF Internet-Drafts", "engineering",
        "https://datatracker.ietf.org/api/v1/doc/document/", ("datatracker.ietf.org",),
        topic="software", integration="ietf-api", collection="Internet standards"),
    Source("ietf-rfcs", "ietf", "RFC Editor", "engineering",
        "https://www.rfc-editor.org/rfcrss.xml", ("rfc-editor.org", "ietf.org", "datatracker.ietf.org"),
        topic="software", collection="Internet standards"),
    Source("openalex-computing", "openalex", "OpenAlex Computer Science", "research",
        "https://api.openalex.org/works", ("doi.org", "openalex.org", "arxiv.org"),
        topic="research", integration="openalex-api", collection="Research Radar", coverage="journal", headline_only=True),
    # Added on top of the query above, never instead of it: leading AI, systems, data, security
    # and software-engineering venues (ids in app.provider_ingestion.OPENALEX_TOP_VENUES).
    Source("openalex-top-venues", "openalex", "OpenAlex Top Computing Venues", "research",
        "https://api.openalex.org/works", ("doi.org", "openalex.org", "arxiv.org"),
        topic="research", integration="openalex-api", collection="Research Radar", coverage="journal", headline_only=True),
    # A third OpenAlex query, also additive: more conference venues (app.provider_ingestion.OPENALEX_MORE_VENUES).
    Source("openalex-more-venues", "openalex", "OpenAlex Conference Papers", "research",
        "https://api.openalex.org/works", ("doi.org", "openalex.org", "arxiv.org"),
        topic="research", integration="openalex-api", collection="Research Radar", coverage="journal", headline_only=True),
    Source("hf-daily-papers", "hugging-face-papers", "Hugging Face Daily Papers", "research",
        "https://huggingface.co/api/daily_papers?limit=50", ("arxiv.org",),
        topic="research", integration="hf-papers-api", collection="Research Radar", coverage="preprint", headline_only=True),
    # Metadata only, twice a day: the free IEEE key allows 200 calls a day. Without the key nothing is fetched.
    Source("ieee-xplore-conferences", "ieee", "IEEE Xplore Conference Papers", "research",
        "https://ieeexploreapi.ieee.org/api/v1/search/articles", ("doi.org", "ieeexplore.ieee.org"),
        topic="research", integration="ieee-xplore-api", collection="Research Radar", coverage="journal",
        headline_only=True, refresh_minutes=720),
    # Recent computing papers already being cited (1 request per check, at most one a second across the
    # whole process). Without SEMANTIC_SCHOLAR_API_KEY nothing is fetched.
    Source("semantic-scholar-cited", "semantic-scholar", "Semantic Scholar: Cited New Papers", "research",
        "https://api.semanticscholar.org/graph/v1/paper/search/bulk", ("doi.org", "arxiv.org", "semanticscholar.org"),
        topic="research", integration="semantic-scholar-api", collection="Research Radar", coverage="journal",
        headline_only=True, refresh_minutes=360),
    Source("dblp-computing", "dblp", "DBLP Systems Research", "research",
        "https://sparql.dblp.org/sparql", ("doi.org", "dblp.org", "arxiv.org"),
        topic="research", integration="dblp-api", collection="Research Radar", coverage="journal", headline_only=True),
    *(Source(f"hf-{kind}-{owner.casefold()}", "hugging-face-hub", f"Hugging Face · {owner} {kind}",
        "engineering", f"https://huggingface.co/api/{kind}?author={owner}", ("huggingface.co",),
        topic="ai", integration="hugging-face-api", collection="AI releases", coverage="release")
      for kind, owners in (("models", ("Qwen", "google", "meta-llama", "mistralai", "deepseek-ai", "HuggingFaceTB")),
                           ("datasets", ("HuggingFaceFW", "HuggingFaceTB", "allenai"))) for owner in owners),
    Source("mcp-registry", "mcp-registry", "Official MCP Registry", "engineering",
        "https://registry.modelcontextprotocol.io/v0.1/servers", ("registry.modelcontextprotocol.io", "github.com"),
        topic="ai", integration="mcp-registry-api", collection="Developer tools", coverage="release"),
    # React moved from facebook/react to react/react; the API redirects the old path, and a token-carrying
    # request never follows redirects. Stored release links keep the original repository path (see
    # provider_ingestion.MOVED_REPOSITORIES). uv's release notes are long: 75 releases were 7.4 MB, over
    # the 5 MB download cap, so it asks for 25 per check (about 2.5 MB; it publishes about weekly).
    *(Source(f"github-history-{ident}", "github-releases", label, "engineering",
        f"https://api.github.com/repos/{repo}/releases?per_page={per_page}", ("github.com",),
        topic="software", integration="github-releases-api", collection="Developer tools", coverage="release",
        article_paths=(f"/{link_repo}/releases/tag/",))
      for ident, label, repo, link_repo, per_page in (
        ("kubernetes", "Kubernetes", "kubernetes/kubernetes", "kubernetes/kubernetes", 75),
        ("uv", "uv", "astral-sh/uv", "astral-sh/uv", 25),
        ("react", "React", "react/react", "facebook/react", 75),
        ("node", "Node.js", "nodejs/node", "nodejs/node", 75))),
    *(Source(f"sec-{slug}", "sec-edgar", f"{label} · SEC filings", "news",
        f"https://data.sec.gov/submissions/CIK{cik}.json", ("sec.gov",),
        topic="bigtech", integration="sec-api", collection="Official updates", region="North America")
      for slug, label, cik in (("apple", "Apple", "0000320193"), ("microsoft", "Microsoft", "0000789019"),
          ("nvidia", "NVIDIA", "0001045810"), ("alphabet", "Alphabet", "0001652044"),
          ("amazon", "Amazon", "0001018724"))),
    Source("eu-technology-law", "eur-lex", "EUR-Lex Technology Policy", "news",
        "https://publications.europa.eu/webapi/rdf/sparql", ("eur-lex.europa.eu",),
        topic="industry", integration="eur-lex-api", collection="Official updates", region="Europe"),
    *(Source(f"stack-{site}", "stack-exchange", label, "engineering",
        f"https://api.stackexchange.com/2.3/questions?site={site}", (host,),
        topic="software", integration="stack-exchange-api", collection="Engineering discussions", coverage="discussion", headline_only=True)
      for site, label, host in (("stackoverflow", "Stack Overflow", "stackoverflow.com"),
          ("softwareengineering", "Software Engineering Stack Exchange", "softwareengineering.stackexchange.com"),
          ("devops", "DevOps Stack Exchange", "devops.stackexchange.com"))),
)

BY_ID = {source.id: source for source in DEFAULT_SOURCES}
GROUPS = tuple(dict.fromkeys(s.group for s in DEFAULT_SOURCES))
KINDS = ("all", "news", "research", "engineering", "video", "podcast", "status")
# The front page, the email briefs and catch-up read English sources by default. Other languages stay in the
# archive and appear when a reader picks them under "Source language". "und" feeds publish in English.
DEFAULT_LANGUAGE = "en"
ENGLISH_SOURCE_IDS = frozenset(source.id for source in DEFAULT_SOURCES
                               if source.language.split("-", 1)[0] in ("en", "und"))


def english_source(row):
    """True when the row's source publishes in English (rows from unknown sources are kept)."""
    source_id = row.get("source_id") if isinstance(row, dict) else None
    return source_id not in BY_ID or source_id in ENGLISH_SOURCE_IDS


LANGUAGES = {code: label for code, label in (
    ("en", "English"), ("fr", "French"), ("de", "German"), ("ja", "Japanese"), ("ko", "Korean"),
    ("pt-BR", "Portuguese (Brazil)"), ("es-MX", "Spanish (Mexico)"), ("es-ES", "Spanish (Spain)"),
    ("es-419", "Spanish (Latin America)"), ("nl", "Dutch"),
    ("zh-CN", "Chinese (Simplified)"), ("zh-TW", "Chinese (Traditional)"), ("ar", "Arabic"),
    ("und", "Not specified"),
    ("tr", "Turkish"), ("pl", "Polish"), ("fa", "Persian"), ("vi", "Vietnamese"),
    ("th", "Thai"),
) if any(source.language == code for source in DEFAULT_SOURCES)}
LANGUAGES.update({source.language: source.language for source in DEFAULT_SOURCES if source.language not in LANGUAGES})
