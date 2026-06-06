# IG Prism OSINT CLI v3

A colorful, modular, provider-based Instagram analytics shell for **public/authorized data only**.

Tool name: **IG Prism OSINT CLI**

It uses documented provider APIs such as Apify Actors. It does **not** log in to Instagram, does **not** use your Instagram password, and does **not** include anti-bot bypass code.

## What changed in v3

- Better command names and typo aliases, such as `biogrphy` → `biography`.
- `doctor` checks token/config/browser/output.
- `feature_status` shows which commands are provider-backed or local.
- `comment_help` explains exactly how to use comments.
- `comments <post_or_reel_url>` and `wcommented <post_or_reel_url>` are first-class commands.
- Raw provider responses are autosaved under `output/<target>/raw/`.
- Firefox/browser integration: `open_profile`, `dorks`, `dork_profile`, `dork_all`, `browser_search`.
- Safer public dorking commands. These open public search pages in your browser; they do not scrape Google/Bing results.
- More fallback payload variants for Apify Actors whose input schemas differ.

## Install

```bash
cd ~/Downloads
unzip instagram_analytics_cli_v3.zip
cd instagram_analytics_cli_v3

python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
nano .env
```

Add your Apify token:

```env
APIFY_TOKEN=apify_api_your_real_token_here
```
creat the file name 
config.yaml
AND
copy the content or code of 
config.yaml.example 

 
## Run

```bash
python main.py nasa
```

Then inside the shell:

```text
doctor
feature_status
open_profile
info
posts
captions
hashtags
mentions
top_posts
engagement_rate
export_csv
```

## Comments usage

Comments require a specific public post or reel URL.

```text
comment_help
comments https://www.instagram.com/p/SHORTCODE/
comments https://www.instagram.com/reel/SHORTCODE/
wcommented https://www.instagram.com/p/SHORTCODE/
```

`comments` fetches comment rows.

`wcommented` summarizes who commented and how many times.

`comments_preview` only reads preview comments already embedded in post rows, if the post provider returns them.

## Firefox / public dork commands

These commands open searches in Firefox by default.

```text
open_profile
dorks
dork_profile
dork_username
dork_posts
dork_reels
dork_hashtag skincare
dork_mentions nasa
dork_all
browser_search "site:instagram.com nasa reel"
set_browser xdg-open
```

Change browser permanently in `config.yaml`:

```yaml
browser:
  command: firefox
  search_engine: google
```

You can use `xdg-open` if Firefox command is not available:

```text
set_browser xdg-open
```

## Main commands

### Profile

```text
info
userid
biography
followers_count
followings_count
profile_pic
verified_status
```

### Content and text

```text
posts
photos
videos
reels
albums
mediatype
captions
photodes
hashtags
mentions
keywords
likes
comments_preview
top_posts
engagement_rate
```

### Comments

```text
comment_help
comments <post_or_reel_url>
wcommented <post_or_reel_url>
```

### Tags

```text
tagged
wtagged
tagged_posts
tagged_users
```

### Network

```text
followers
followings
mutuals
network_stats
```

Full follower/following lists depend on a provider Actor that supports those lists. If the Actor returns zero rows, test the Actor manually in Apify Console and check whether the target is private, missing, or restricted by the Actor.

### Discovery

```text
hashtag_search skincare
location_search delhi
trending_music
trending_hashtags
```

### Export

```text
export_json
export_csv
export_excel
where_saved
```

## Output folders

```text
output/
  <target>/
    profile/
    followers/
    followings/
    media/
    captions/
    hashtags/
    comments/
    tagged/
    exports/
    raw/
```

## Docker

```bash
docker compose build
docker compose run --rm ig-analytics nasa
```

## Troubleshooting

### HTTP 401 user-or-token-not-found

Your provider token is not loaded or invalid.

```bash
set -a
source .env
set +a
curl -sS -H "Authorization: Bearer $APIFY_TOKEN" https://api.apify.com/v2/users/me | python -m json.tool
```

### Biography missing

Run:

```text
raw
```

If the provider returned an error row like `not_found`, the profile may be private, deleted, misspelled, or not supported by the Actor.

### Comments error

Use a post/reel URL, not only a username:

```text
comments https://www.instagram.com/p/SHORTCODE/
```

### Tagged schema error

V3 tries these input names automatically: `username`, `usernames`, `instagramUsernames`, and `directUrls`. If all fail, the actor schema changed or the actor is unavailable.

## Safety boundaries

This tool is for your own accounts, public accounts, or accounts you have permission to analyze. It does not provide private data access, credential discovery, password reset probing, or anti-bot bypass.
