"""Encrypted notebooks (owner, 2026-12-18: "also add option to encrypt
notebook"; per item, so merging still works; unlocked until Notes closes).

A notebook with a password keeps, in notebook.json,

    "encryption": {"v": 1, "kdf": "scrypt", "n": 32768, "r": 8, "p": 1,
                   "salt": <base64>, "check": <base64>}
    "title": ""   and   "enc_title": <base64>

and every page item as

    {"id", "t", "type", "enc": <base64>}

where "enc" is AES-256-GCM (12-byte nonce in front) of the item's other
fields as JSON, its kind and time bound to it as associated data (so they
cannot be changed, or a ciphertext moved to another kind of item, unseen).
The id, the time it changed and its kind stay readable, so
git's merge (kite-notes-merge) matches items on two computers WITHOUT the
password, also in the push that finishes after Notes has closed; what is in
the item (points, words, colours, places) is not. Pictures and PDFs are
encrypted whole and named by a keyed hash of their contents, with a nonce
derived from that hash too: the same picture added on two computers is the
same file, byte for byte, so git sees no conflict, and the name tells nothing
about the picture. The associated data of every encryption starts with the
notebook's id, so an item or file copied into another notebook does not open
there.

The password (NFC-normalised) gives a master key with scrypt (64 MB, about
0.2 s here); two keys are derived from it, one for AES and one for names and
file nonces. They are kept only in memory while Notes runs and never written
anywhere. A forgotten password cannot be recovered.

Changing the password is crash-safe: notebook.json first gets the new
settings plus the old key sealed under the new one ("previous"; the keys
before it in the list "older"), so every item and file opens with the new
password whether it was rewritten yet or not. They stay (since 1.1.3):
another computer that was offline may have written pages with the old key,
which come in with a later pull; they are sealed with the new key when their
page is next saved. Until then somebody with the old password and the files
can read those pages, and only those: the old key opens nothing that was
written with the new one, and does not lead to it.

Beside the sealed keys stand the salts of their passwords ("salts", since
1.1.10; a salt is no secret): so git's merge, which knows no password, sees
whether one computer's settings open what the other one wrote (covers()).
When neither does, both got a password of their own: nothing is merged until
somebody has typed the other one, too (Notebook.join).

The AES itself is python3-cryptography's (Debian's package, a dependency of
kite-notes); it is imported only when an encrypted notebook is used, so
everything else works without it.
"""
import base64
import hashlib
import hmac
import json
import os
import unicodedata

CHECK = b"KiteOS Notes"
SCRYPT = {"n": 2 ** 16, "r": 8, "p": 1}
KEEP = ("id", "t", "type")              # what stays readable in an encrypted item


class NeedsLibrary(RuntimeError):
    pass


class WrongPassword(ValueError):
    pass


def available():
    try:
        _aes()
        return True
    except NeedsLibrary:
        return False


def _aes():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as e:
        raise NeedsLibrary("Encrypted notebooks need the python3-cryptography package") from e
    return AESGCM


def _b64(data):
    return base64.b64encode(data).decode("ascii")


def _unb64(text):
    return base64.b64decode(text.encode("ascii"), validate=True)


def derive(password, params):
    """The 32-byte master key for PASSWORD with a notebook's scrypt settings."""
    password = unicodedata.normalize("NFC", password)
    return hashlib.scrypt(password.encode("utf-8"), salt=_unb64(params["salt"]), n=int(params["n"]),
                          r=int(params["r"]), p=int(params["p"]), maxmem=256 * 1024 * 1024, dklen=32)


def _sub(master, purpose):
    return hmac.new(master, b"kite-notes " + purpose, hashlib.sha256).digest()


def aes_key(master):
    return _sub(master, b"aes")


def file_key(master):
    return _sub(master, b"files")


def new_params(password, nb_id):
    """Settings for a new password, and its master key."""
    params = {"v": 1, "kdf": "scrypt", "salt": _b64(os.urandom(16))}
    params.update(SCRYPT)
    master = derive(password, params)
    params["check"] = encrypt_bytes(master, nb_id, CHECK, b"check")
    return params, master


def fits(master, params, nb_id):
    """True when MASTER is the key of these settings (a password changed on
    another computer makes a key kept in memory stop fitting)."""
    try:
        return decrypt_bytes(master, nb_id, params["check"], b"check") == CHECK
    except (ValueError, KeyError, TypeError):
        return False


def unlock(password, params, nb_id):
    """The master key, or WrongPassword."""
    master = derive(password, params)
    if not fits(master, params, nb_id):
        raise WrongPassword("That is not the password of this notebook")
    return master


def wrap_previous(new_master, old_master, nb_id):
    return encrypt_bytes(new_master, nb_id, old_master, b"previous")


def unwrap_previous(master, nb_id, data):
    try:
        return decrypt_bytes(master, nb_id, data, b"previous")
    except ValueError:
        return None


def seal_former(new_master, former, nb_id):
    """The settings that keep the FORMER keys, [(key, its password's salt or
    "" when that is not known)], the latest first, for whoever has the new
    one: {"previous", "older", "salts"}. Notes before 1.1.3 knows only "previous"."""
    return _with_former([(wrap_previous(new_master, key, nb_id), salt) for key, salt in former])


def _with_former(sealed):
    out = {}
    if sealed:
        out["previous"] = sealed[0][0]
        out["salts"] = [salt for _key, salt in sealed]
    if sealed[1:]:
        out["older"] = [key for key, _salt in sealed[1:]]
    return out


def _former(params):
    """[(sealed key, its password's salt or "")] of PARAMS itself, the latest first."""
    older, salts = params.get("older"), params.get("salts")
    sealed = [x for x in [params.get("previous")] + (older if isinstance(older, list) else []) if isinstance(x, str)]
    salts = [x if isinstance(x, str) else "" for x in salts] if isinstance(salts, list) else []
    return list(zip(sealed, salts + [""] * len(sealed)))


def _chains(params):
    chains = params.get("chains")
    return {salt: x for salt, x in chains.items() if isinstance(x, dict)} if isinstance(chains, dict) else {}


def former_pairs(master, nb_id, params):
    """[(key, its password's salt or "")] of every former password that whoever
    has MASTER can know, the latest first. What a merge brought from another
    computer's settings is sealed with one of these keys ("chains")."""
    known, chains, at = [(master, params.get("salt") or "")], _chains(params), 0
    while at < len(known):
        key, salt = known[at]
        for sealed, its in _former(params if at == 0 else chains.get(salt) or {}):
            found = unwrap_previous(key, nb_id, sealed)
            if found and all(found != k for k, _s in known):
                known.append((found, its))
        at += 1
    return known[1:]


def former_keys(master, nb_id, params):
    return [key for key, _salt in former_pairs(master, nb_id, params)]


def former_salts(params):
    """The salts of the password of PARAMS and of those before it, as long as they are known: what needs no password to see."""
    known, chains, at = [params.get("salt") or ""], _chains(params), 0
    while at < len(known):
        known += [salt for _key, salt in _former(params if at == 0 else chains.get(known[at]) or {}) if salt and salt not in known]
        at += 1
    return known


def covers(params, other, base=None):
    """Does the password of PARAMS open everything that was written with the
    one of OTHER? BASE: the settings that both had. (Notes before 1.1.10 says
    only that there was a former password: the one that both knew.)"""
    if other.get("salt") in former_salts(params):
        return True
    return bool(params.get("previous")) and "salts" not in params and base is not None and other.get("salt") == base.get("salt")


FORMER = ("previous", "older", "salts", "files", "more_files")


def united(params, other):
    """The settings PARAMS, which cover OTHER, with everything that only those
    say: former keys and files' former names, sealed with the key of OTHER as they are."""
    out, chains = dict(params), _chains(params)
    if params.get("salt") == other.get("salt"):
        mine = _former(params)
        known, keys = {salt for _key, salt in mine if salt}, {key for key, _salt in mine}
        out.update(_with_former(mine + [(k, x) for k, x in _former(other) if (x not in known if x else k not in keys)]))
        out.update(_with_names(_name_lists(params) + _name_lists(other)))
    else:
        _add_chain(chains, other.get("salt"), other)
    for salt, chain in _chains(other).items():
        _add_chain(chains, salt, chain)
    if chains:
        out["chains"] = chains
    return out


def _add_chain(chains, salt, params):
    one = {k: params[k] for k in FORMER if k in params}
    if not one or not salt:
        return
    there = chains.get(salt)
    chains[salt] = {k: v for k, v in united(dict(there, salt=salt), dict(one, salt=salt)).items() if k in FORMER} if there else one


def _with_names(lists):
    lists = [x for n, x in enumerate(lists) if x not in lists[:n]]
    return dict({"files": lists[0]} if lists else {}, **({"more_files": lists[1:]} if lists[1:] else {}))


def _name_lists(params):
    more = params.get("more_files")
    return [x for x in [params.get("files")] + (more if isinstance(more, list) else []) if isinstance(x, str)]


def former_names(master, nb_id, params, there=lambda _name: True):
    """{former file name: name now} of PARAMS and all that a merge added to it. Two computers can have sealed a file under
    two names, and one of them has taken its password off again since: the name counts of which a file is THERE."""
    names, chains, out = {}, _chains(params), {}
    for key, salt, one in [(master, "", params)] + [(k, x, chains.get(x) or {}) for k, x in former_pairs(master, nb_id, params)]:
        for sealed in _name_lists(one):
            for old, new in open_names(key, nb_id, sealed).items():
                if isinstance(new, str) and new not in names.setdefault(old, []):
                    names[old].append(new)
    for old in names:
        ways, seen = [old], [old]
        while ways:                     # (one that had two passwords after each other: to the end)
            ways = [n for n in names.get(ways.pop(0), ()) if n not in seen] + ways
            seen += [n for n in ways if n not in seen]
        ends = [n for n in seen[1:] if n not in names] or seen[1:]
        out[old] = next((n for n in ends + seen[1:] if there(n)), ends[0] if ends else old)
    return out


def seal_names(master, nb_id, names):
    """{former file name: name now}, sealed (the name of a plain file is a
    hash of what is in it, so it does not stand in the notebook readable)."""
    return encrypt_bytes(master, nb_id, json.dumps(names, sort_keys=True).encode("utf-8"), b"names")


def open_names(master, nb_id, data):
    """What seal_names() sealed; {} when there is none or it does not open."""
    if not isinstance(data, str):
        return {}
    try:
        names = json.loads(decrypt_bytes(master, nb_id, data, b"names").decode("utf-8"))
    except ValueError:
        return {}
    return names if isinstance(names, dict) else {}


def _ad(nb_id, extra=b""):
    return nb_id.encode("utf-8") + (b"|" + extra if extra else b"")


def encrypt_bytes(master, nb_id, data, extra=b""):
    nonce = os.urandom(12)
    return _b64(nonce + _aes()(aes_key(master)).encrypt(nonce, data, _ad(nb_id, extra)))


def decrypt_bytes(master, nb_id, text, extra=b""):
    """The plain bytes, or ValueError (wrong key, changed or damaged data)."""
    try:
        raw = _unb64(text) if isinstance(text, str) else text
        return _aes()(aes_key(master)).decrypt(raw[:12], raw[12:], _ad(nb_id, extra))
    except NeedsLibrary:
        raise
    except Exception as e:              # noqa: BLE001  (InvalidTag, bad base64: all "cannot open")
        raise ValueError("cannot decrypt") from e


def seal_file(master, nb_id, data):
    """A picture or PDF: (encrypted bytes, keyed name stem). The same file
    gives the same bytes and name (nonce from the keyed hash): no git
    conflict when two computers add it."""
    digest = hmac.new(file_key(master), data, hashlib.sha256).digest()
    nonce = digest[:12]
    sealed = nonce + _aes()(aes_key(master)).encrypt(nonce, data, _ad(nb_id, b"file"))
    return sealed, digest.hex()[:32]


def open_file(master, nb_id, sealed):
    return decrypt_bytes(master, nb_id, sealed, b"file")


def _item_ad(item):
    return ("%s|%s" % (item.get("type", ""), item.get("t", ""))).encode("utf-8")


class ItemCodec:
    """Encrypts and decrypts one notebook's page items. It remembers what it
    read, so an item that did not change is written back with the SAME
    ciphertext: git then sees only the items that really changed (new
    ciphertext for every item on every save would rewrite the whole page in
    the history and make every item look changed on both computers)."""

    def __init__(self, key, nb_id, older=()):
        self.key = key
        self.nb_id = nb_id
        self.older = [k for k in older if k]    # the keys of former passwords, the latest first
        self.known = {}                 # item id -> (plain JSON, type|t, enc)

    @staticmethod
    def _plain(item):
        return json.dumps({k: v for k, v in item.items() if k not in KEEP}, sort_keys=True,
                          separators=(",", ":"), ensure_ascii=False)

    def decrypt(self, item):
        """A stored item as the app uses it. An item that does not open (a
        damaged line) comes back as None and is left out."""
        if "enc" not in item:
            return item                 # written before the notebook was encrypted
        fields = None
        for key in [self.key] + self.older:
            try:
                fields = json.loads(decrypt_bytes(key, self.nb_id, item["enc"], _item_ad(item)).decode("utf-8"))
                break
            except (ValueError, UnicodeDecodeError):
                continue
        if not isinstance(fields, dict):
            return None
        plain = dict(fields)
        for k in KEEP:
            if k in item:
                plain[k] = item[k]
        if key is self.key:             # written with an older key: rewritten at the next save
            self.known[item["id"]] = (self._plain(plain), _item_ad(item), item["enc"])
        return plain

    def open_file(self, sealed):
        for key in [self.key] + self.older:
            try:
                return open_file(key, self.nb_id, sealed)
            except ValueError:
                continue
        raise ValueError("cannot decrypt")

    def encrypt(self, item):
        plain = self._plain(item)
        ad = _item_ad(item)
        known = self.known.get(item.get("id"))
        if known and known[0] == plain and known[1] == ad:
            enc = known[2]
        else:
            enc = encrypt_bytes(self.key, self.nb_id, plain.encode("utf-8"), ad)
        self.known[item["id"]] = (plain, ad, enc)
        out = {k: item[k] for k in KEEP if k in item}
        out["enc"] = enc
        return out
