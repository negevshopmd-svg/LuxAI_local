"""Map Whisper, CLD2 and subtitle language codes to the installed NLLB vocabulary."""
from __future__ import annotations

# Full source tags from the pinned tokenizer. Do not accept arbitrary strings as model tokens.
_TAGS = frozenset("""
ace_Arab ace_Latn acm_Arab acq_Arab aeb_Arab afr_Latn ajp_Arab aka_Latn amh_Ethi apc_Arab
arb_Arab ars_Arab ary_Arab arz_Arab asm_Beng ast_Latn awa_Deva ayr_Latn azb_Arab azj_Latn
bak_Cyrl bam_Latn ban_Latn bel_Cyrl bem_Latn ben_Beng bho_Deva bjn_Arab bjn_Latn bod_Tibt
bos_Latn bug_Latn bul_Cyrl cat_Latn ceb_Latn ces_Latn cjk_Latn ckb_Arab crh_Latn cym_Latn
dan_Latn deu_Latn dik_Latn dyu_Latn dzo_Tibt ell_Grek eng_Latn epo_Latn est_Latn eus_Latn
ewe_Latn fao_Latn pes_Arab fij_Latn fin_Latn fon_Latn fra_Latn fur_Latn fuv_Latn gla_Latn
gle_Latn glg_Latn grn_Latn guj_Gujr hat_Latn hau_Latn heb_Hebr hin_Deva hne_Deva hrv_Latn
hun_Latn hye_Armn ibo_Latn ilo_Latn ind_Latn isl_Latn ita_Latn jav_Latn jpn_Jpan kab_Latn
kac_Latn kam_Latn kan_Knda kas_Arab kas_Deva kat_Geor knc_Arab knc_Latn kaz_Cyrl kbp_Latn
kea_Latn khm_Khmr kik_Latn kin_Latn kir_Cyrl kmb_Latn kon_Latn kor_Hang kmr_Latn lao_Laoo
lvs_Latn lij_Latn lim_Latn lin_Latn lit_Latn lmo_Latn ltg_Latn ltz_Latn lua_Latn lug_Latn
luo_Latn lus_Latn mag_Deva mai_Deva mal_Mlym mar_Deva min_Latn mkd_Cyrl plt_Latn mlt_Latn
mni_Beng khk_Cyrl mos_Latn mri_Latn zsm_Latn mya_Mymr nld_Latn nno_Latn nob_Latn npi_Deva
nso_Latn nus_Latn nya_Latn oci_Latn gaz_Latn ory_Orya pag_Latn pan_Guru pap_Latn pol_Latn
por_Latn prs_Arab pbt_Arab quy_Latn ron_Latn run_Latn rus_Cyrl sag_Latn san_Deva sat_Beng
scn_Latn shn_Mymr sin_Sinh slk_Latn slv_Latn smo_Latn sna_Latn snd_Arab som_Latn sot_Latn
spa_Latn als_Latn srd_Latn srp_Cyrl ssw_Latn sun_Latn swe_Latn swh_Latn szl_Latn tam_Taml
tat_Cyrl tel_Telu tgk_Cyrl tgl_Latn tha_Thai tir_Ethi taq_Latn taq_Tfng tpi_Latn tsn_Latn
tso_Latn tuk_Latn tum_Latn tur_Latn twi_Latn tzm_Tfng uig_Arab ukr_Cyrl umb_Latn urd_Arab
uzn_Latn vec_Latn vie_Latn war_Latn wol_Latn xho_Latn ydd_Hebr yor_Latn yue_Hant zho_Hans
zho_Hant zul_Latn
""".split())

# The model distinguishes scripts. For a bare language code use its usual written form.
_ALIASES = """
af:afr am:amh ar:arb as:asm az:azj ba:bak be:bel bg:bul bn:ben bo:bod bs:bos ca:cat cs:ces cy:cym
da:dan de:deu el:ell en:eng es:spa et:est eu:eus fa:pes fi:fin fo:fao fr:fra gl:glg gu:guj ha:hau
he:heb hi:hin hr:hrv ht:hat hu:hun hy:hye id:ind is:isl it:ita ja:jpn jw:jav jv:jav ka:kat kk:kaz
km:khm kn:kan ko:kor lb:ltz ln:lin lo:lao lt:lit lv:lvs mg:plt mi:mri mk:mkd ml:mal mn:khk mr:mar
ms:zsm mt:mlt my:mya ne:npi nl:nld nn:nno no:nob nb:nob oc:oci pa:pan pl:pol ps:pbt pt:por ro:ron
ru:rus sa:san sd:snd si:sin sk:slk sl:slv sn:sna so:som sq:als sr:srp su:sun sv:swe sw:swh ta:tam
te:tel tg:tgk th:tha tk:tuk tl:tgl tr:tur tt:tat uk:ukr ur:urd uz:uzn vi:vie yi:ydd yo:yor zh:zho
ak:aka ay:ayr bm:bam dz:dzo eo:epo ee:ewe fj:fij ga:gle gd:gla gn:grn ig:ibo ks:kas ku:kmr
ky:kir lg:lug or:ory om:gaz qu:quy rw:kin sm:smo st:sot ti:tir tn:tsn ts:tso tw:twi ug:uig wo:wol
xh:xho zu:zul iw:heb fil:tgl rum:ron ger:deu fre:fra chi:zho dut:nld ara:arb fas:pes
"""
_DEFAULTS = {tag.split("_")[0]: tag for tag in sorted(_TAGS)}
_DEFAULTS.update(ace="ace_Latn", bjn="bjn_Latn", zho="zho_Hans", knc="knc_Latn")
CODES = {tag: tag for tag in _TAGS}
CODES.update(_DEFAULTS)
for pair in _ALIASES.split():
    alias, name = pair.split(":")
    CODES[alias] = _DEFAULTS[name]
CODES["zh-Hant"] = "zho_Hant"


def source_code(value: str) -> str:
    """Normalize e.g. en-US and zh-TW without losing full NLLB tags."""
    if not isinstance(value, str):
        return ""
    if value in CODES:
        return value
    name = value.lower().replace("_", "-")
    if name.startswith(("zh-hant", "zh-tw", "zh-hk", "zh-mo")):
        return "zh-Hant"
    base = name.partition("-")[0]
    return base if base in CODES else ""


def detect(text: str) -> str:
    """Local character n-grams. Defer to the short-text rules on uncertain samples."""
    try:
        import pycld2
    except ImportError:
        return ""
    try:
        reliable, _, choices = pycld2.detect(text[:4096], isPlainText=True, bestEffort=True)
        _, code, share, _ = choices[0]
        if reliable and share >= 70:
            return source_code(code)
    except (pycld2.error, ValueError, RuntimeError):
        pass
    return ""
