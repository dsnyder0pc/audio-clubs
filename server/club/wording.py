"""Checks on what members write for other members to read: "My system" on Profile
(DESIGN.md D31; the "usually busy" line it also checked went in D34). Writing there is agreeing to share it,
so the club checks it first. Anything it refuses is never changed quietly: the member is told
why, and what they typed stays in the box for them to fix.

Refused:
- profanity and slurs, in any letter case, with common letter swaps such as 0 for o;
- email addresses and phone numbers, which members share only with their own switches (D13);
- web links, to keep out advertising and worse.

The word list is kept as SHA-256 hashes (the first 16 hex digits of each lowercased word) so this
public repo doesn't spell out slurs. To add a word, add the hash that this prints:
    python3 -c 'import hashlib,sys; print(hashlib.sha256(sys.argv[1].lower().encode()).hexdigest()[:16])' WORD
Each form needs its own hash (plural, -ing and so on): stripping endings would refuse innocent
words that happen to start with a short one.
"""
import hashlib
import re
import unicodedata

_BLOCKED = frozenset({
    "0033728f0fbc83a0", "0247356447579159", "0249b1b3020d8be5", "044eb98b18769b88", "05b71b9303ad6c74",
    "066e6872d9312d71", "06a1d8bf7fc210de", "08a841e996781e9e", "09bcdd1e2a6d7313", "0c64f3ba82e066a2",
    "0ce875d620076b53", "0f28c4960d96647e", "0fcb77e9e0077de5", "11cf8376a1575fdc", "120f6e5b4ea32f65",
    "122a0b1b7faef7f6", "12e6274e4309293e", "132f87c2e55b184d", "14a40534ce45bcf4", "158869a97379229b",
    "16ea09fc78ca83ca", "17bde8b4064612e2", "1837bc2c546d46c7", "190c9a4ea2008926", "1b0f93c2886c5724",
    "1b83044895756d26", "1ce99fbe332c5003", "1e02eec4f1095143", "2062f80093066633", "22fc75e65a0e9d34",
    "235e285376cb0d3b", "245c20d383aea7a8", "24dce6a4da3fb576", "262f86db0ac788ad", "26578569a290ecbe",
    "268651b3ece98010", "2b3240970c71346b", "2d2332f38d6c0213", "2da888fb5e7c5a6f", "2f284d1cda8d5ef8",
    "2f5f6ce5ae30b54a", "30a989afc82c0a21", "31506a8448a761a4", "32bac578d6ad1ae7", "33001aa1977963ad",
    "3314b0999a53aafe", "333f7618092958c7", "341d56384afc0f47", "37b57d5556b63cda", "3e8716c272e524b1",
    "3f975152b427b9c5", "3ff9947148032e99", "402f7ebd98864afe", "4140197ec7959b1c", "41b4d5e85655f1b3",
    "428cc39e867f3776", "45cd3e1bb472d8e2", "45fb7c3b72b6856c", "4a973ffe49f9e346", "517ae3f73216da64",
    "522788b65f01ccc0", "566f532d486c9477", "5a49390d35662cdc", "5a9d9dcefb56e593", "5b3ae48be122f7ed",
    "5cb6ba4a9d88885c", "63333e4b5d1cde54", "64663baadbbfb004", "6556c1a58444e10f", "664cb9bf0d58c4ac",
    "665cb762e3bc03d0", "67b00a61dca81d55", "6ac3c336e4094835", "6dbe0f85a074203f", "6faca5ade9a90ed6",
    "72568faa36530ee3", "7595d27f5a2390b1", "7bc671151cbfaee7", "7c4a5c242b72a23d", "80d71140f751394c",
    "819837a1df89760e", "82159dd02870c13e", "822dbbb9bf70ba35", "83621b34ec5955e5", "83b5897518591c6c",
    "8544771bd2f498e6", "85fc17f7069acd39", "87d1690e74a1d827", "886d51e97ad7931d", "89133bc00e9b3eb8",
    "8c5c04391361cbf4", "8f5083e3e5c7dc89", "92a9bf818e7e0002", "9320f7d84c0c5076", "937d56e49744d206",
    "958ce5c321d25499", "986c99004163a6c5", "98b52c4b6b7d1f48", "9915ba2d822280f2", "9ae315a94e428a7e",
    "9edf9912dddbf3ce", "a232fffa484258ed", "a24efab8d957af0a", "a364a83772daf56c", "a40ccba874d28799",
    "acd9193a33ddc5c6", "affc875700667e07", "b04a8a4006358447", "b2a7d488cf78ce74", "b371dbc4b0268fd4",
    "b601d5e9e6c9804e", "b690cdbe59f14b3b", "b81d6dc25832a854", "b95151710c73b048", "bb0689e399cca9d9",
    "bb209d506bb8b178", "bb61ef40814ce34c", "bcd1642bca163da3", "bd331fb1d24298f5", "bdb1cc258d6976aa",
    "c1cabb6f6e431f9c", "c2c3b68b48832afd", "c3de533e9b7fe63b", "ca20947c0a06692b", "cc02032349c833ac",
    "ccff74c2d57f45d2", "cf6317330479b9c8", "d11215a13d66dbd3", "d751137f9b2fa20d", "d75a838dc758ba17",
    "d95b1fc7856571b0", "dac40f30b62e1cdc", "daec0c235d3135fc", "dc2abe4ed2d8a549", "dcb50ee3659fb742",
    "dcd2ee35085fdfb0", "dd92623b0a4b255f", "df736257aa81e4a7", "e388b89852d4dbb0", "e512a05583448f44",
    "e7282d82ac6c9ebf", "e78429d19cd5a4b5", "e7b98c6aa5b944e0", "e9143a29033d9145", "ec100bb59f1a1e49",
    "ed6bf432aec21f9a", "eef3bd091670c344", "f13fe8a4c3bd7391", "f1a5fb56076acc84", "f50c51ed2315dcf3",
    "f9d0d9b18ae9033a", "fb96c27642b4bd11", "fd4a7d87841eed48",
})

_SWAPS = str.maketrans({"0": "o", "1": "i", "!": "i", "3": "e", "4": "a", "@": "a", "5": "s", "$": "s", "7": "t", "+": "t"})
_INVISIBLE = re.compile(r"[\u200b-\u200f\u2060\ufeff]")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")

EMAIL = re.compile(r"[\w.+-]+\s*(@|\(at\)|\[at\])\s*[\w-]+(\.[\w-]+)+", re.I)
# 602-555-0123, (602) 555 0123, 555.0123, +1 602 555 0123, 6025550123. Model numbers like
# RP-8000F, "Model 350 2000" and years like 1975 1982 don't match.
PHONE = re.compile(r"(?<![\w-])(\+?1[\s.-])?(\(\d{3}\)\s?|\d{3}[\s.-])\d{3}[\s.-]\d{4}(?![\w-])"  # with an area code
                   r"|(?<![\w.-])\d{3}[.-]\d{4}(?![\w-])"  # 555-0123: without one, only with a dash or dot
                   r"|(?<!\w)\d{10,11}(?!\w)")  # 6025550123
LINK = re.compile(r"(https?://|www\.|\b[a-z0-9-]+\.(com|net|org|info|biz|io|co|us|me|ly|ru|xyz|shop|store|online|site)\b)", re.I)

PROFANITY = "Please keep it friendly. One of those words isn't one the club shows to members."
CONTACT = "Please leave out email addresses and phone numbers. The sharing choices on this page share those."
LINKS = "Please leave out web links."


def tidy(text, limit):
    """Plain text: no control or invisible characters, at most one blank line in a row, trimmed."""
    text = unicodedata.normalize("NFC", str(text))
    text = _INVISIBLE.sub("", _CONTROL.sub("", text.replace("\r\n", "\n").replace("\r", "\n")))
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:limit]


def _hash(word):
    return hashlib.sha256(word.encode()).hexdigest()[:16]


def _words(text):
    plain = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    for raw in re.findall(r"[a-z0-9!@$+]+", plain):
        for word in (re.sub(r"[^a-z]", "", raw.translate(_SWAPS)),  # sh1t, @ss
                     re.sub(r"[^a-z]", "", raw)):  # a word followed by "!" or "$"
            yield word
            yield re.sub(r"(.)\1{2,}", r"\1", word)  # fuuuun reads as fun


def problem(text):
    """Why this text can't be shown to other members, in words for the member, or None."""
    if not text:
        return None
    if EMAIL.search(text) or PHONE.search(text):
        return CONTACT
    if LINK.search(text):
        return LINKS
    if any(_hash(w) in _BLOCKED for w in _words(text) if w):
        return PROFANITY
    return None
