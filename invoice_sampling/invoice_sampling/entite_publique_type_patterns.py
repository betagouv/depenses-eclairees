"""Regex de classification entité publique (ordre = priorité)."""

from __future__ import annotations

from typing import Final

# (code_type, motif unique — alternatives avec |)
# L'ordre compte : un même code peut apparaître plusieurs fois (priorités localisées).
ENTITE_PUBLIQUE_TYPE_PATTERN_ORDER: Final[tuple[tuple[str, str], ...]] = (
    ('UGAP', r'(?:^ugap\b)|(?:\bviaposte\b)|(?:\blog.issimo\b)|(?:^dp1\b)|(?:^dp 1\b)|(?:^dp2\b)|(?:^dp 2\b)'),
    (
        'MINISTERE_INTERIEUR',
        r'(?:\bpolice judiciaire\b)|(?:\bministere de l interieur\b)|(?:\bministere de linterieur\b)'
        r'|(?:\bministere de linterieu r\b)|(?:\bministere interieur\b)|(?:\bmin interieur\b)|(?:\bprefecture\b)'
        r'|(?:\bpolice\b)|(?:\bgendarmerie\b)|(?:\bdipn\d*\b)|(?:\bprefecture de police\b)|(?:\bddsp\b)'
        r'|(?:\bsecurite publique\b)|(?:\bsgami\b)|(?:\bsgcd\b)|(?:\bcaserne\b)|(?:\bministere des outre mer\b)'
        r'|(?:\bministere de l interie)|(?:\binter ieur\b)|(?:\bmiomcti\b)',
    ),
    (
        'MINISTERE_JUSTICE',
        r'(?:\bministere de la justice\b)|(?:\bministere de la justi ce\b)|(?:\bministere de justice\b)'
        r'|(?:\bministere justice\b)|(?:\bministere justi ce\b)|(?:\bmin justice\b)|(?:\bmin de la justice\b)'
        r'|(?:\btribunal\b)|(?:\bcour d appel\b)|(?:\bcour de cassation\b)|(?:\bmaison d arret\b)|(?:\bmaison de justice\b)'
        r'|(?:\bparquet\b)|(?:\bgreffe\b)|(?:\badministration penitentiaire\b)|(?:\bpalais de justice\b)|(?:\bpalais justice\b)',
    ),
    (
        'MINISTERE_EDUCATION',
        r'(?:\bministere de l education\b)|(?:\bministere education\b)|(?:\bmin education\b)|(?:\bministere de l education nationa\b)'
        r'|(?:\bministere ens sup\b)|(?:\bministere enseignement superieur\b)|(?:\bministere educ\b)|(?:\bleducation national\b)'
        r'|(?:\benseignement sup\b)|(?:\bmesri\b)|(?:\bmen office\b)|(?:\bmen\b)|(?:\brectorat\b)|(?:\bacademie\b)'
        r'|(?:\beducation nationale\b)|(?:\bdsden\b)|(?:\binspection academique\b)|(?:\bcned\b)|(?:\bcanope\b)|(?:\breseau canope\b)',
    ),
    (
        'MINISTERE_FINANCES',
        r'(?:\bministere de l economie\b)|(?:\bministere des finances\b)|(?:\bministere finances\b)|(?:\bmin finances\b)'
        r'|(?:\bmin economie\b)|(?:\bmin budg\b)|(?:\bdirection generale des finances\b)|(?:\bdgfip\b)|(?:\bddfip\b)'
        r'|(?:\btresor public\b)|(?:\bfinances publiques\b)'
        r'|(?:\bminefe\b)|(?:\bminifi\b)|(?:\baife\b)|(?:\bdsaf\b)|(?:\btracfin\b)|(?:\benfip\b)|(?:\bdouane\b)'
        r'|(?:\bdgccrf\b)|(?:\bdae\b)|(?:\beconomiques et financiers\b)',
    ),
    (
        'MINISTERE_ARMEE',
        r'(?:\bministere des armees\b)|(?:\bministere armee\b)|(?:\bministere armees\b)|(?:\bministere de la defense\b)'
        r'|(?:\bministere de la defens\b)|(?:\bministere defense\b)|(?:\bmin defense\b)|(?:\bministere de l arm\b)'
        r'|(?:\bdga\b)|(?:\bdirection generale de l armement\b)|(?:\bbase aerienne\b)|(?:\bbase navale\b)|(?:\barmee\b)'
        r'|(?:\bonacvg\b)|(?:\bonac\b)|(?:\bsgdsn\b)|(?:\bsecret.*defense\b)|(?:\beconomat des armees\b)',
    ),
    (
        'MINISTERE_SANTE',
        r'(?:\bministere de la sante\b)|(?:\bministere sante\b)|(?:\bmin sante\b)|(?:\bministere social\b)'
        r'|(?:\bministere sante et\b)|(?:\baffaires sociales\b)',
    ),
    (
        'MINISTERE_TRAVAIL',
        r'(?:\bministere du travail\b)|(?:\bministere travail\b)|(?:\bmin travail\b)|(?:\bministere de l emploi\b)'
        r'|(?:\batlas soutenir\b)',
    ),
    (
        'MINISTERE_CULTURE',
        r'(?:\bministere de la culture\b)|(?:\bministere culture\b)|(?:\bmin culture\b)'
        r'|(?:\bimprimerie nationale\b)|(?:\bdila\b)|(?:\bradio france\b)',
    ),
    (
        'MINISTERE_ECOLOGIE',
        r'(?:\bministere de la transition ecologique\b)|(?:\bministere transition ecolog\b)|(?:\bministere ecologie\b)'
        r'|(?:\bministere ecologique\b)|(?:\bministere de l environnement\b)|(?:\bministere environnement\b)'
        r'|(?:\bministere de l ecologie\b)|(?:\bministere de la transition\b)|(?:\bministere de la transition ecolo\b)'
        r'|(?:\bministere transition\b)|(?:\btransition ecolog)|(?:\btrans ecolog\b)|(?:\bministere trans ecolog\b)'
        r'|(?:\becologiq)|(?:\becologi\b)|(?:\bmte\b)|(?:\bmtes\b)|(?:\bdgac\b)'
        r'|(?:\bdirection generale de l aviation\b)|(?:\bdirection generale aviation civi\b)'
        r'|(?:\bdirection generale.*aviation\b)',
    ),
    (
        'MINISTERE_AGRI',
        r'(?:\bministere de l agriculture\b)|(?:\bministere agriculture\b)|(?:\bministere agri\b)|(?:\bmin agriculture\b)'
        r'|(?:\bmasa\b)|(?:\bministere de l agricultu\b)|(?:\bagricultu\b)',
    ),
    ('MINISTERE_AFF_ETR', r'(?:\bmeae\b)|(?:\bministere de l europe\b)|(?:\bministere europe\b)|(?:\baffaires etrangeres\b)|(?:\baffaires etrang\b)'),
    ('MINISTERE_TRANSPORTS', r'(?:\bministere des transports\b)|(?:\bministere transport\b)|(?:\bmin transport\b)'),
    (
        'MINISTERE',
        r'(?:^ministere\b)|(?:\bministere de\b)|(?:\bministere des\b)|(?:\bministere du\b)|(?:\bministere de la\b)|(?:\bministere de l\b)'
        r'|(?:\bmin\. de\b)|(?:\bmin\. des\b)|(?:\bministeres sociaux\b)|(?:\bdinum\b)|(?:\bdnum\b)',
    ),
    (
        'ASSEMBLEE',
        r'(?:\bassemblee nationale\b)|(?:\bsenat\b)|(?:\bpresidence de la republique\b)'
        r'|(?:\bconseil constitutionnel\b)|(?:\bconseil d etat\b)|(?:\belysee\b)',
    ),
    ('AEROPORT', r'(?:\baeroport\b)|(?:\baerogare\b)'),
    (
        'PORT',
        r'(?:^port\b)|(?:\bport de\b)|(?:\bport du\b)|(?:\bport d\b)|(?:\bport autonome\b)|(?:\bgrand port\b)'
        r'|(?:\bgpmm\b)|(?:\bgd port\b)|(?:\bport fluvio\b)',
    ),
    ('LYCEE', r'(?:\blycee\b)|(?:\bpolyvalent\b)'),
    (
        'ECOLE',
        r'(?:^ecole\b)|(?:\becole (elementaire|maternelle|primaire)\b)|(?:\bcollege\b)|(?:\bmaternelle\b)|(?:\belementaire\b)'
        r'|(?:\bprimaire\b)|(?:\bcreche\b)|(?:\bgarderie\b)|(?:\bscolaire\b)|(?:\binstitut d)|(?:\bgroupe scolaire\b)'
        r'|(?:\bpetite enfance\b)|(?:\benfance\b)|(?:\bcite scolaire\b)|(?:\bperiscolaire\b)',
    ),
  # ---------------------------------------------------------------------------
    (
        'CENTRE_HOSPITALIER',
        r'(?:\bdsn ap hp\b)|(?:\bap[\s-]?hp\b.{0,50}\bcampus\b)|(?:\bcampus\b.{0,50}\bap[\s-]?hp\b)|(?:\baphp\b.{0,50}\bcampus\b)',
    ),
    (
        'UNIVERSITE',
        r'(?:\buniversite\b)|(?:\buniv\b)|(?:\bamu\b)|(?:\binsa\b)|(?:\biut\b)|(?:\biep\b)|(?:\bens\b)|(?:\bensam\b)'
        r'|(?:\becole normale superieure\b)|(?:\bcrous\b)|(?:\bgrande ecole\b)|(?:\bhec paris\b)|(?:\bkedge\b)'
        r'|(?:\bagroparistech\b)|(?:\bschool\b)|(?:\bbusiness school\b)|(?:\bskema\b)|(?:\bcampus universitaire\b)'
        r'|(?:\bcampus de\b)|(?:\bpole universitaire\b)|(?:\bsciences po\b)|(?:\bfaculte\b)|(?:\bufr\b)'
        r'|(?:\bformation superieure\b)|(?:\bchancellerie\b.{0,60}\buniversite\b)|(?:\buniversite[a-z]{3,}\b)'
        r'|(?:\bvetagro\b)|(?:\bcentralesupelec\b)|(?:\bpolytechnique\b)|(?:\bsupaero\b)|(?:\bisae\b)',
    ),
    (
        'FORMATION',
        r'(?:\bcfa\b)|(?:\bgreta\b)|(?:\bcentre formation\b)|(?:\bifpa\b)|(?:\bcfpp\b)|(?:\bcnfpt\b)|(?:\bcentre de formation\b)'
        r'|(?:\bcrpf\b)|(?:\besad\b)|(?:\behesp\b)',
    ),
    (
        'COMMUNE',
        r'(?:^commune de\b)|(?:^commune d\b)|(?:^commune\b)|(?:^com de\b)|(?:^com d\b)|(?:^com com\b)'
        r'|(?:\bcentre technique municipal\b)|(?:\bservices municipaux\b)|(?:\bcentre communal\b)|(?:\bcentre municipal\b)',
    ),
    ('MAIRIE', r'(?:^mairie\b)|(?:\bhotel de ville\b)'),
    ('VILLE', r'(?:^ville de\b)|(?:^ville d\b)|(?:^ville du\b)|(?:^ville les\b)|(?:^ville la\b)'),
    (
        'PATRIMOINE',
        r'(?:\bcentre des monuments\b)|(?:\bmonuments nationaux\b)|(?:\bmusee\b)|(?:\bmuseum\b)|(?:\bmnhn\b)'
        r'|(?:\bmediatheque\b)|(?:\bbibliotheque\b)|(?:\breunion des musees nationaux\b)|(?:\bespace cultural\b)'
        r'|(?:\bpatrimoine\b)|(?:\bmusees\b)|(?:\bchemins du patrimoine\b)|(?:\boppic\b)|(?:\batelier des musees\b)'
        r'|(?:\bcite de la musique\b)',
    ),
    (
        'OPERATEUR',
        r'(?:\befs\b)|(?:\betablissement francais du sang\b)|(?:\bfrancais du sang\b)|(?:\betab francais du sang\b)',
    ),
    (
        'CENTRE_HOSPITALIER',
        r'(?:\bhopitaux\b)|(?:\bhopital\b)|(?:\bhospitalier\b)|(?:\bhospit\b)|(?:\bhop\b)|(?:\bchu\b)|(?:\bchru\b)|(?:\bchi\b)'
        r'|(?:\bchs\b)|(?:\bch [a-z])|(?:^ch [a-z])|(?:^ch\b)|(?:\baphp\b)|(?:\bhp pitie\b)|(?:\bhp mond\b)|(?:\bgrpe hospit\b)'
        r'|(?:\brobert debre\b)|(?:\bepsmd\b)|(?:\bmamp\b)|(?:\bbicetre\b)|(?:\blariboisiere\b)|(?:^centre hospitalier\b)'
        r'|(?:\bcentre hospitalier\b)|(?:\bcentre de soins\b)|(?:\bcentre medico\b)|(?:\bcentre hospital\b)|(?:\bcentre de sante\b)'
        r'|(?:\bcentre medical\b)|(?:\bctre hospitalier\b)|(?:\bctre hospital\b)|(?:\behpad\b)|(?:\bmaison de retraite\b)'
        r'|(?:\bmaison de sante\b)|(?:\bsan ouest\b)|(?:\bsst\b)|(?:\bsante au travail\b)|(?:\bpole sante\b)|(?:\bugecam\b)'
        r'|(?:\bmondor\b)|(?:\bhp\b)|(?:\bhosp\b)|(?:\bcentre jean perrin\b)|(?:\boncolog\b)|(?:\besi\b)'
        r'|(?:\basso hospitaliere\b)|(?:\bcanssm\b)|(?:\bfilieris\b)|(?:\bgip mipih\b)'
        r'|(?:\b(?:chu|chru|chi|hopital|hp)\b.{0,40}\bclinique\b)|(?:\bclinique\b.{0,40}\b(?:chu|chru|chi|hopital|hp)\b)',
    ),
    (
        'SDIS',
        r'(?:\bsdis\b)|(?:\bservice departemental d incendie\b)|(?:\bpompiers\b)|(?:\bcentre de secours\b)'
        r'|(?:\bsecours\b)|(?:\bcis\b)|(?:\bincendie et secour\b)|(?:\bcentre d incendie\b)',
    ),
    (
        'SECURITE_SOCIALE',
        r'(?:\bcpam\b)|(?:\bcnam\b)|(?:\bcorsam\b)|(?:\bassurance maladie\b)|(?:\bcaisse primaire\b)'
        r'|(?:\bcnmss\b)|(?:\bursaf\b)|(?:\bacoss\b)|(?:\bcti\b)',
    ),
    ('CAF', r'(?:\bcaf\b)|(?:\bcaisse allocations familiales\b)|(?:\bcaisse allocation\b)|(?:\bcnaf\b)'),
    (
        'CONSEIL_DEPARTEMENTAL',
        r'(?:^conseil departemental\b)|(?:\bconseil general\b)|(?:\bconseil dep\b)|(?:\bconseil dept\b)|(?:\bconseil deptal\b)'
        r'|(?:^departement\b)|(?:\bdepartement du\b)|(?:\bdepartement de la\b)|(?:\bdepartement de\b)|(?:\bdepartement d)'
        r'|(?:\bdepartemental\b)|(?:^dept de\b)|(?:^dept du\b)|(?:^dept d\b)|(?:\bdeptal\b)|(?:^cd\d{2,3}\b)|(?:^cd \d{2,3}\b)'
        r'|(?:\bhotel du departement\b)|(?:\bdirection dept\b)|(?:\bcd\d{2,3}\b)'
        r'|(?:\bcite administrative\b)|(?:\bcite admin\b)|(?:\bcentre administratif\b)|(?:\bctre administratif\b)',
    ),
    ('CONSEIL_REGIONAL', r'(?:^conseil regional\b)|(?:\bconseil regional\b)|(?:\bregion\b)'),
    (
        'COMMUNAUTE',
        r'(?:\bcommunaute d.agglomeration\b)|(?:\bcommunaute agglomeration\b)|(?:\bcom agglo\b)|(?:\bcommunaute de communes\b)'
        r'|(?:\bcommunaute urbaine\b)|(?:\bcommunaute\b)|(?:\bcommunes\b)|(?:\bagglomeration\b)|(?:\bagglo\b)|(?:\bmetropole\b)'
        r'|(?:\bcu\b)|(?:\bca\b)|(?:\bvichy communaute\b)|(?:\bmontpellier mediterranee\b)'
        r'|(?:\bsyndicat mixte\b)|(?:\bcentre intercommunal\b)',
    ),
    (
        'INSERTION',
        r'(?:\bsiae\b)|(?:\baia de\b)|(?:\baia atelier\b)|(?:\bepdahaa\b)|(?:\beppdcsi\b)|(?:\batelier industriel\b)'
        r'|(?:\bepnak\b)|(?:\bepide\b)',
    ),
    (
        'OPH',
        r'(?:\bhabitat\b)|(?:\bcoop habitat\b)|(?:\boph\b)|(?:\bopac\b)|(?:\balliade\b)|(?:\blogem\b)|(?:\bresidence\b)',
    ),
    ('CULTURE', r'(?:\bconservatoire\b)|(?:\bopera\b)|(?:\btheatre\b)|(?:\bfrancas\b)'),
    ('LOISIRS', r'(?:\bpiscine\b)|(?:\bcentre loisirs\b)|(?:\bcentre de loisirs\b)|(?:\bloisirs\b)|(?:\bcreps\b)|(?:\btourisme\b)'),
    (
        'TRANSPORT',
        r'(?:\bmobilites\b)|(?:\btisseo\b)|(?:\bratp\b)|(?:\bsncf\b)|(?:\brtm\b)|(?:\btransports en commun\b)'
        r'|(?:\boperateur de transport\b)|(?:\bidfm\b)|(?:\bile de france mobilite\b)',
    ),
    ('RETRAITE', r'(?:\bagirc arrco\b)|(?:\bagirc\b)|(?:\barrco\b)|(?:\bcnav\b)|(?:\bretraite\b)'),
    ('CAISSE_DEPOTS', r'(?:\bcdc\b)|(?:\bcaisse des depots\b)|(?:\bla poste\b)'),
    (
        'OPERATEUR',
        r'(?:\bademe\b)|(?:\bofii\b)|(?:\bofb\b)|(?:\banses\b)|(?:\bansm\b)|(?:\binrap\b)|(?:\bifremer\b)|(?:\bonf\b)|(?:\bcnrs\b)'
        r'|(?:\bcnes\b)|(?:\binserm\b)|(?:\binria\b)|(?:\binsee\b)|(?:\bineris\b)|(?:\bfranceagrimer\b)|(?:\bopco\b)'
        r'|(?:\bfrance travail\b)|(?:\bpole emploi\b)|(?:\bexpertise france\b)|(?:\bmeteo france\b)|(?:\bobservatoire\b)'
        r'|(?:\boffice national des forets\b)|(?:\boffice francais\b)|(?:\bvnf\b)|(?:\bvoies navigables de france\b)'
        r'|(?:\bcnsa\b)|(?:\bmsa\b)|(?:\bsociete du grand paris\b)|(?:\binao\b)|(?:\bigesa\b)|(?:\binstitut national\b)'
        r'|(?:\binst nat\b)|(?:\binstitut de recherche\b)|(?:\bagence nationale\b)|(?:\bars\b)|(?:\bdreal\b)|(?:\bdrea\b)'
        r'|(?:\bcea\b)|(?:\bautorite de surete nucleaire\b)|(?:\bans\b)|(?:\banct\b)|(?:\bfrance competences\b)|(?:\binstitut\b)'
        r'|(?:\bandpc\b)|(?:\bcentre de gestion de la fonction publique\b)|(?:\bcgfp\b)|(?:\binrae\b)|(?:\bird\b)'
        r'|(?:\bcanal de provence\b)|(?:\bbusiness france\b)|(?:\bfrance televisions\b)|(?:\barte geie\b)'
        r'|(?:\bagence nationale de sante\b)|(?:\bagce nationale de sante\b)|(?:\bsante publiq\b)'
        r'|(?:\bsante publique\b)|(?:\bpro btp\b)|(?:\bcentre national de la recherche\b)'
        r'|(?:\bants\b)|(?:\bign\b)|(?:\binpi\b)',
    ),
    (
        'CCI',
        r'(?:\bcci\b)|(?:\bccit\b)|(?:\bcma\b)|(?:\bchambre de commerce\b)|(?:\bchambre d agriculture\b)'
        r'|(?:\bchambre des metiers\b)|(?:\bchambre metiers\b)|(?:\bchambre regionale\b)',
    ),
    (
        'REGIE',
        r'(?:\bregie\b)|(?:\bregie eau\b)|(?:\bregie des eaux\b)|(?:\bsyndicat des eaux\b)|(?:\bassainissement\b)|(?:\beau et\b)'
        r'|(?:\bl eau\b)',
    ),
    ('SOLIDARITE', r'(?:\bccas\b)|(?:\bcentre communal d action sociale\b)|(?:\bcias\b)|(?:\bmaison des solidarites\b)|(?:\bmaison de services au public\b)|(?:\bcentre social\b)|(?:\bservice social\b)|(?:\bmaison des\b)|(?:\bmaison de quartier\b)|(?:\bmaison d accueil\b)|(?:\baction sociale\b)|(?:\bcentre accueil\b)'),
    ('BANQUE', r'(?:\bbanque de france\b)|(?:\bcredit municipal\b)'),
)

# Filet UGAP : appliqué uniquement si aucun type métier ne matche (voir entite_publique_types).
UGAP_GENERIC_FALLBACK_PATTERN: Final[str] = (
    r'(?:\bscc\b)|(?:\bsccp\b)|(?:\bplateforme technique et logi\b)|(?:\bcentre technique et logistique\b)'
    r'|(?:\bplateforme logistique\b)|(?:\blogistique\b)|(?:\bmagasin\b)|(?:\bcentre public\b)|(?:\beclpn\b)'
    r'|(?:\bcentre administratif\b)|(?:\bctre administratif\b)|(?:\bcentre de gestion\b)|(?:\bdelegation\b)'
    r'|(?:\bservice informatique\b)|(?:\bugap\b)|(?:\bdistritec\b)|(?:\bsiege\b).{0,20}\bugap\b'
)

ENTITE_PUBLIQUE_TYPE_PATTERNS: Final[dict[str, str]] = dict(ENTITE_PUBLIQUE_TYPE_PATTERN_ORDER)
