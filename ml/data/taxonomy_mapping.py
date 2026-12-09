"""Civic department taxonomy mapping for NYC 311, CFPB transfer experiments, and EN/TE/Tanglish corpus."""

from __future__ import annotations

# Maps NYC 311 complaint_type substrings (lowercase) -> VYORA AI civic department code
NYC311_TO_DEPARTMENT: list[tuple[tuple[str, ...], str]] = [
    (("water system", "water leak", "water quality", "sewer", "plumbing", "unsanitary condition"), "WATER"),
    (("electric", "street light", "traffic signal condition", "electrical"), "ELECTRICITY"),
    (("street condition", "sidewalk condition", "curb", "highway condition", "bridge condition", "pothole", "street sign"), "ROADS"),
    (("rodent", "food poisoning", "mosquit", "mold", "unsanitary pigeon", "standing water", "indoor air"), "HEALTH"),
    (("noise", "blocked driveway", "illegal parking", "homeless", "panhandling", "graffiti", "non-emergency police", "safety"), "POLICE"),
    (("building/use", "construction", "general construction", "elevator", "heat/hot water", "paint/plaster", "animal", "park"), "MUNICIPAL"),
    (("dirty condition", "missed collection", "sanitation", "derelict", "litter", "air quality", "dead tree", "damaged tree", "overgrown tree"), "ENVIRONMENT"),
    (("taxi", "for hire vehicle", "bus stop", "ferry"), "TRANSPORT"),
    (("school", "doe"), "EDUCATION"),
    (("tax", "consumer complaint", "license", "permit"), "REVENUE"),
]


def map_nyc311_record_to_department(record: dict) -> str | None:
    """Adapt an NYC 311 record into the 10-department VYORA civic taxonomy."""
    ctype = (record.get("complaint_type") or "").lower()
    desc = (record.get("descriptor") or "").lower()
    combined = f"{ctype} {desc}"

    for patterns, dept_code in NYC311_TO_DEPARTMENT:
        if any(pat in combined for pat in patterns):
            return dept_code
    return None


def nyc311_record_to_text(record: dict) -> str:
    """Construct clean descriptive text from an NYC 311 record."""
    parts = [
        record.get("complaint_type") or "",
        record.get("descriptor") or "",
        record.get("location_type") or "",
    ]
    return ". ".join(p.strip() for p in parts if p and p.strip())


# Documented multilingual civic corpus (English, Telugu script, Tanglish, noisy/misspelled)
# Tuple format: (text, department_code, language_tag, split_hint)
MULTILINGUAL_CIVIC_CORPUS: list[tuple[str, str, str, str]] = [
    # WATER
    ("There is no drinking water supply in our street for three days.", "WATER", "en", "train"),
    ("Tap water has foul smell and looks contaminated with sewage.", "WATER", "en", "train"),
    ("Main drinking water pipeline burst near junction causing heavy leakage.", "WATER", "en", "train"),
    ("Drainage water overflowing onto colony road since morning.", "WATER", "en", "train"),
    ("మా వీధిలో మూడు రోజులుగా తాగునీరు రావడం లేదు.", "WATER", "te", "train"),
    ("మా ఇంటి దగ్గర డ్రైనేజీ కాలువ పొంగిపోతోంది.", "WATER", "te", "train"),
    ("Maa area lo three days nunchi water supply ledu, please solve cheyyandi.", "WATER", "te-en", "train"),
    ("Maa street main road daggara water pipe leak avutundi.", "WATER", "te-en", "train"),
    ("Water suply stoped for 4 days in ward 8, dringking water problem.", "WATER", "noisy", "test"),
    ("తాగునీటి పైప్ లైన్ పగిలి నీరు వృథా అవుతోంది.", "WATER", "te", "test"),
    ("There is a pipeline leakage near the main road.", "WATER", "en", "test"),
    ("Colony lo drainage overflow avutundi chala smell vastundi.", "WATER", "te-en", "val"),

    # ELECTRICITY
    ("Frequent power outages in our locality every evening for two hours.", "ELECTRICITY", "en", "train"),
    ("Street lights are not working in our street creating safety issues at night.", "ELECTRICITY", "en", "train"),
    ("Damaged electric pole leaning dangerously near school gate with live wire sparking.", "ELECTRICITY", "en", "train"),
    ("Transformer making loud sparking noise and voltage fluctuating.", "ELECTRICITY", "en", "train"),
    ("మా కాలనీలో రాత్రి నుండి కరెంట్ లేదు, ట్రాన్స్‌ఫార్మర్ పాడైంది.", "ELECTRICITY", "te", "train"),
    ("మా వీధిలో వీధి దీపాలు వెలగడం లేదు.", "ELECTRICITY", "te", "train"),
    ("Street lights work avvatledu, night time lo chala problem avutundi.", "ELECTRICITY", "te-en", "train"),
    ("Maa area lo transformer blast ayyi current ledu.", "ELECTRICITY", "te-en", "train"),
    ("Electricty wire sparking near pole, transformer issu.", "ELECTRICITY", "noisy", "test"),
    ("వీధి దీపాలు పనిచేయకపోవడం వల్ల రాత్రి వేళ ప్రమాదం ఉంది.", "ELECTRICITY", "te", "test"),
    ("Current ledu morning nunchi maa veedhilo, voltage fluctuation undi.", "ELECTRICITY", "te-en", "val"),

    # ROADS
    ("Large potholes on main road causing severe traffic accidents.", "ROADS", "en", "train"),
    ("Heavy rainwater waterlogging on arterial road due to damaged culvert.", "ROADS", "en", "train"),
    ("Bridge approach slab has deep cracks and needs urgent repair.", "ROADS", "en", "train"),
    ("Footpath completely broken and encroached near market circle.", "ROADS", "en", "train"),
    ("మా రోడ్డుపై పెద్ద గుంతలు పడి వాహనాలకు ప్రమాదకరంగా ఉంది.", "ROADS", "te", "train"),
    ("వంతెన దగ్గర రోడ్డు పూర్తిగా దెబ్బతింది.", "ROADS", "te", "train"),
    ("Maa colony road motham gunthalu padindi, bike riders padipotunnaru.", "ROADS", "te-en", "train"),
    ("Main road lo chala potholes unnai, rain vaste waterlogging avutundi.", "ROADS", "te-en", "train"),
    ("Road damged badly with big pothols near bus stand.", "ROADS", "noisy", "test"),
    ("వర్షం వల్ల రోడ్డుపై నీరు నిలిచి రాకపోకలకు ఇబ్బందిగా ఉంది.", "ROADS", "te", "test"),
    ("Highway approach road repair cheyyandi chala gunthalu unnai.", "ROADS", "te-en", "val"),

    # HEALTH
    ("Severe mosquito breeding in stagnant drains causing dengue fever cases.", "HEALTH", "en", "train"),
    ("Primary health center lacks essential fever medicines and night doctor.", "HEALTH", "en", "train"),
    ("Request urgent fogging operation in ward due to malaria outbreak.", "HEALTH", "en", "train"),
    ("Hospital premises are unsanitary with medical waste lying outside.", "HEALTH", "en", "train"),
    ("మా ప్రాంతంలో దోమలు విపరీతంగా పెరిగాయి, ఫాగింగ్ చేయండి.", "HEALTH", "te", "train"),
    ("ప్రభుత్వ ఆసుపత్రిలో మందులు మరియు వైద్యుల కొరత ఉంది.", "HEALTH", "te", "train"),
    ("Maa area lo domalu chala ekkuva ayyayi, dengue jwaram vastundi.", "HEALTH", "te-en", "train"),
    ("PHC hospital lo doctor leru medicines levu, immediate health check kavali.", "HEALTH", "te-en", "train"),
    ("Mosqito problem and foggng needed urgently in our ward.", "HEALTH", "noisy", "test"),
    ("దోమల నివారణకు వెంటనే ఫాగింగ్ చర్యలు చేపట్టండి.", "HEALTH", "te", "test"),
    ("Hospital daggara unsanitary condition undi fogging cheyyandi.", "HEALTH", "te-en", "val"),

    # MUNICIPAL
    ("Stray dog menace near residential park injuring children.", "MUNICIPAL", "en", "train"),
    ("Unauthorized commercial construction blocking residential setback.", "MUNICIPAL", "en", "train"),
    ("Public park benches broken and playground lighting missing.", "MUNICIPAL", "en", "train"),
    ("Public toilet near market complex is locked and unmaintained.", "MUNICIPAL", "en", "train"),
    ("పార్కులో ఆట వస్తువులు విరిగిపోయాయి, మరమ్మతు చేయండి.", "MUNICIPAL", "te", "train"),
    ("వీధి కుక్కల బెడద వల్ల పిల్లలు బయటకు వెళ్లలేకపోతున్నారు.", "MUNICIPAL", "te", "train"),
    ("Maa colony park lo maintenance ledu, stray dogs ekkuva unnayi.", "MUNICIPAL", "te-en", "train"),
    ("Birth certificate municipal office lo delay avutundi.", "MUNICIPAL", "te-en", "train"),
    ("Stray dogs menac near playground and public toilet dirty.", "MUNICIPAL", "noisy", "test"),
    ("అక్రమ నిర్మాణం వల్ల పక్కన ఉన్న ఇళ్లకు ఇబ్బంది కలుగుతోంది.", "MUNICIPAL", "te", "test"),
    ("Municipal park gate broken and stray animals inside.", "MUNICIPAL", "en", "val"),

    # POLICE
    ("Repeated chain snatching and lack of night police patrolling in area.", "POLICE", "en", "train"),
    ("Traffic signal at main crossroads not functioning causing dangerous collisions.", "POLICE", "en", "train"),
    ("Gas cylinder leak and fire hazard reported at warehouse near homes.", "POLICE", "en", "train"),
    ("Loudspeaker noise past midnight disturbing elderly residents.", "POLICE", "en", "train"),
    ("మా వీధిలో రాత్రి వేళ పోలీసు గస్తీ పెంచాలి, దొంగతనాలు జరుగుతున్నాయి.", "POLICE", "te", "train"),
    ("ట్రాఫిక్ సిగ్నల్ పనిచేయక ప్రమాదాలు జరుగుతున్నాయి.", "POLICE", "te", "train"),
    ("Night time lo police patrolling ledu, safety threat chala ekkuva undi.", "POLICE", "te-en", "train"),
    ("Fire accident danger undi gas leak smell vastundi police help kavali.", "POLICE", "te-en", "train"),
    ("Police patroling needed at night due to theft and safety threat.", "POLICE", "noisy", "test"),
    ("అగ్ని ప్రమాదం జరిగే అవకాశం ఉంది వెంటనే రక్షణ చర్యలు తీసుకోండి.", "POLICE", "te", "test"),
    ("Main junction lo traffic signal work avvatledu accident bhayam undi.", "POLICE", "te-en", "val"),

    # REVENUE
    ("Land record survey number mismatch in revenue passbook.", "REVENUE", "en", "train"),
    ("Pending income and caste certificate verification at mandal revenue office.", "REVENUE", "en", "train"),
    ("Crop loss disaster relief compensation not credited to farmers.", "REVENUE", "en", "train"),
    ("Encroachment reported on government tank bed revenue land.", "REVENUE", "en", "train"),
    ("మండల రెవెన్యూ కార్యాలయంలో కుల ధృవీకరణ పత్రం ఆలస్యం అవుతోంది.", "REVENUE", "te", "train"),
    ("భూమి రికార్డులలో సర్వే నంబర్ తప్పుగా నమోదైంది.", "REVENUE", "te", "train"),
    ("Mandal office lo ration card and income certificate delay avutundi.", "REVENUE", "te-en", "train"),
    ("Revenue passbook lo land record correction cheyyandi.", "REVENUE", "te-en", "train"),
    ("Revenu certficate verification pending for 2 months at tehsildar.", "REVENUE", "noisy", "test"),
    ("వరద నష్టపరిహారం ఇంకా అందలేదు, రెవెన్యూ అధికారులు స్పందించాలి.", "REVENUE", "te", "test"),
    ("Government land encroachment complaint at revenue office.", "REVENUE", "en", "val"),

    # EDUCATION
    ("Government primary school roof leaking during rain damaging classrooms.", "EDUCATION", "en", "train"),
    ("Mid-day meal quality in government high school is poor and irregular.", "EDUCATION", "en", "train"),
    ("No clean drinking water facility inside government school campus.", "EDUCATION", "en", "train"),
    ("Post-matric scholarship disbursement delayed for college students.", "EDUCATION", "en", "train"),
    ("ప్రభుత్వ పాఠశాలలో తరగతి గది పైకప్పు కారుతోంది, మరమ్మతు చేయండి.", "EDUCATION", "te", "train"),
    ("పాఠశాలలో మధ్యాహ్న భోజన నాణ్యత బాగాలేదు.", "EDUCATION", "te", "train"),
    ("Maa village badi lo drinking water ledu classrooms repair cheyyandi.", "EDUCATION", "te-en", "train"),
    ("Government school lo teacher shortage and scholarship delay undi.", "EDUCATION", "te-en", "train"),
    ("Govt schol clasroom roof leaking and midday meal quality bad.", "EDUCATION", "noisy", "test"),
    ("ప్రభుత్వ పాఠశాలలో తాగునీటి సౌకర్యం కల్పించండి.", "EDUCATION", "te", "test"),
    ("School building repair and benches requirement in mandal school.", "EDUCATION", "en", "val"),

    # TRANSPORT
    ("Morning public RTC bus frequency insufficient for office commuters and students.", "TRANSPORT", "en", "train"),
    ("Bus shelter roof collapsed leaving passengers exposed to sun and rain.", "TRANSPORT", "en", "train"),
    ("Auto drivers overcharging passengers beyond regulated fare meter.", "TRANSPORT", "en", "train"),
    ("Unsafe school zone pedestrian crossing without speed limit signs.", "TRANSPORT", "en", "train"),
    ("మా గ్రామానికి ఉదయం వేళ ఆర్టీసీ బస్సు సౌకర్యం పెంచాలి.", "TRANSPORT", "te", "train"),
    ("బస్సు షెల్టర్ దెబ్బతిని ప్రయాణికులు ఇబ్బంది పడుతున్నారు.", "TRANSPORT", "te", "train"),
    ("Morning time lo RTC bassu ravadam ledu, students ki chala problem.", "TRANSPORT", "te-en", "train"),
    ("Bus stop shelter pagilindi, auto fare overcharging chestunnaru.", "TRANSPORT", "te-en", "train"),
    ("RTC bus frequncy very low and bus sheltr damaged.", "TRANSPORT", "noisy", "test"),
    ("పాఠశాల వద్ద పాదచారుల క్రాసింగ్ భద్రత ఏర్పాటు చేయండి.", "TRANSPORT", "te", "test"),
    ("Public bus route shortage on highway corridor.", "TRANSPORT", "en", "val"),

    # ENVIRONMENT
    ("Garbage has not been collected from colony bins for five days.", "ENVIRONMENT", "en", "train"),
    ("Illegal dumping of plastic and construction waste near lake bed.", "ENVIRONMENT", "en", "train"),
    ("Open burning of plastic waste causing toxic smoke and air pollution.", "ENVIRONMENT", "en", "train"),
    ("Large fallen tree blocking traffic lane after storm winds.", "ENVIRONMENT", "en", "train"),
    ("మా కాలనీలో ఐదు రోజులుగా చెత్త సేకరించడం లేదు, దుర్వాసన వస్తోంది.", "ENVIRONMENT", "te", "train"),
    ("చెరువు వద్ద అక్రమంగా చెత్త వేస్తున్నారు, కాలుష్యం పెరుగుతోంది.", "ENVIRONMENT", "te", "train"),
    ("Maa street lo chetha collect cheyyatledu, plastic burning smoke vastundi.", "ENVIRONMENT", "te-en", "train"),
    ("Road meeda fallen tree padindi traffic block avutundi.", "ENVIRONMENT", "te-en", "train"),
    ("Garbge uncollected for days and illegal waste dumpig near park.", "ENVIRONMENT", "noisy", "test"),
    ("గాలిలో పొగ కాలుష్యం వల్ల శ్వాసకోశ సమస్యలు వస్తున్నాయి.", "ENVIRONMENT", "te", "test"),
    ("Colony dustbin overflow and waste dumping complaint.", "ENVIRONMENT", "te-en", "val"),
]

