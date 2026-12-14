"""Approved E5 v5 claim classifier (2026-12-10), adapted for Oracle extracts.

Use classify_claims(df) on the full, unfiltered, combined HO/DF financial rows
from the validated minimal SQL package. The E5 predicates and precedence are
unchanged except the three approved December 11 storm-CAT Fire refinements.
Financial evidence is evaluated directly in dollars using the approved
thresholds. Research regression checks run outside this module.
"""
from collections import defaultdict
import re
import warnings
import pandas as pd
from ._iso_replay import replay_hoc

M={'Non-Water Storm':'Storm','Water Weather':'Storm','Leak/Burst':'Mechanical/Water','Water NW':'Mechanical/Water','Backup':'Mechanical/Water','Breakdown':'Mechanical/Water','Fire':'Fire','Theft/Vandalism':'Theft/Vandalism','Liability':'Liability'}
physical=set(M)-{'Liability'}; special=['EQ','ord law','cal pak','MEDPAY']; mw={'Leak/Burst','Water NW','Backup','Breakdown'}; storm={'Non-Water Storm','Water Weather'}

# Lean compiled patterns for evidence, not the earlier prototype's pre-ordered proposals.
patterns={
'water':r'\b(?:water|leak\w*|flood\w*|wet|damp\w*|seep\w*|overflow\w*|mold|mildew|moisture|soak\w*|saturat\w*)\b',
'damage':r'\b(?:damag\w*|dmg\w*|broke\w*|crack\w*|shatter\w*|collaps\w*|destroy\w*|stain\w*|struck|crash\w*|soak\w*|fell on|fell onto|fell through)\b',
'no_damage':r'\bno (?:visible |physical |property |reported |actual )?damag\w*\b|\bno damage\b',
'leak':r'\bleak\w*\b|\bburst\b|\b(?:broken|broke|ruptured|cracked) (?:water )?(?:pipe|plumbing|water line|supply line)\b',
'no_leak':r'\b(?:no|not|without|does not observe any|no evidence of) (?:any )?(?:water )?(?:leak\w*|(?:broken |burst |leaking )?pipes?)\b|\bno water damage\b',
'gas':r'\bgas leak\w*\b|leak\w* (?:of|from) (?:natural )?gas',
'pipe':r'\b(?:pipes?|piping|plumbing|water ?line|water main|supply line|sewer line|drain(?:age)? line|slab leak|toilet tank)\b',
'pipe_fail':r'\b(?:pipes?|plumbing|water ?line|water main|supply line)\b.{0,30}\b(?:leak\w*|broke\w*|burst|ruptur\w*|crack\w*|fail\w*)\b|\b(?:leak\w*|broke\w*|burst|ruptur\w*|crack\w*)\b.{0,25}\b(?:pipes?|plumbing|water ?line|water main|supply line)\b|\bslab leak\b',
'roof':r'\b(?:roof\w*|skylight|window|siding|exterior)\b',
'defect':r'poor workmanship|construction defect|faulty (?:construction|installation|roof)|improper(?:ly)? install|lack of maintenance|wear and tear|\brot\w*\b|deteriorat\w*',
'rain':r'\b(?:rains?|rained|raining|rainfall|rainwater|rainstorms?|precipitation|storm water|stormwater)\b',
'wind':r'\b(?:winds?|windstorms?|windy|hail|hailstorms?|lightning|tornado(?:es|s)?|hurricanes?)\b',
'impact':r'\b(?:blown|blew|blow\w*|tore|torn|rip\w*|struck|hit|knock\w*|lift\w*|fell|fallen|broken|broke|down|collaps\w*|damag\w*|dent\w*)\b',
'freeze':r'\b(?:frozen|froze|freez\w*|extreme cold|cold weather)\b',
'snow':r'\b(?:snow\w*|ice load|weight of ice)\b',
'load':r'\b(?:collaps\w*|weight|load|heavy snow|crush\w*|cav\w*|broke|buckl\w*|fell|falling)\b',
'melt_snow':r'ice dam|snow melt|melting snow',
'nonweather_freeze':r'frozen (?:food|meat|grocer)|snow ski|snowboard|snowmobile|snow globe',
'flood':r'\b(?:flash flood\w*|flood ?waters?|rising flood|storm surge|mud\s*slides?|land\s*slides?|mud\s*flows?|debris flow)\b|(?:river|creek).{0,25}(?:overflow\w*|flood\w*)',
'mud':r'\b(?:mud\s*slides?|land\s*slides?|mud\s*flows?|debris flow)\b',
'app':r'\b(?:dishwasher|washing machine|washer|refrigerator|refrigator|fridge|freezer|water heater|hot water tank|ice[ -]?maker|garbage disposal|air condition\w*|hvac|a/c|ac unit|swamp cooler|water softener|pool pump|pool motor|sump pump)\b',
'app_fail':r'\b(?:dishwasher|washing machine|washer|refrigerator|refrigator|fridge|freezer|water heater|hot water tank|ice[ -]?maker|garbage disposal|air conditioner|hvac|a/c|ac unit|water softener|pool pump|sump pump)\b.{0,40}\b(?:leak\w*|fail\w*|broke\w*|burst|malfunction\w*|overflow\w*|stopped|went out|not working|blew up)\b|\b(?:leak\w*|fail\w*|broken|burst|overflow\w*)\b.{0,18}\b(?:from|of|in|on|to) (?:the |a )?(?:dishwasher|washing machine|washer|refrigerator|fridge|freezer|water heater|ice[ -]?maker|air conditioner)\b',
'app_line':r'\b(?:dishwasher|washer|washing machine|refrigerator|fridge|ice[ -]?maker|water heater|air conditioner)\b.{0,18}\b(?:hose|line|connection|connector)\b|\b(?:hose|line|connection|connector)\b.{0,18}\b(?:to|of|on|from|for) (?:the |a )?(?:dishwasher|washer|washing machine|refrigerator|fridge|ice[ -]?maker|water heater|air conditioner)\b',
'fixed':r'\b(?:behind|near|beside|next to|in the wall|under the slab|in the ceiling|in the floor)\b',
'food':r'\b(?:food|meat|grocer\w*)\b',
'spoil':r'\b(?:spoil\w*|went bad|rott\w*|thaw\w*|lost food)\b',
'consequence':r'\b(?:damag\w*|dmg\w*|flood\w*|soak\w*|wet|saturat\w*|water everywhere|standing water|water coming|water into|water throughout)\b',
'back':r'\b(?:backed up|backing up|back[ -]?up|backflow|sewage|clog\w*|blockage|obstruct\w*)\b',
'drain':r'\b(?:sewer\w*|sewage|drain\w*|septic|toilet\w*|tub\w*|sink\w*|cleanout)\b',
'overflow':r'\boverflow\w*\b',
'fixture_valve':r'\b(?:valve|supply line|tank broke|tank cracked)\b',
'running':r'\b(?:left (?:the )?(?:water |faucet |tub |sink |hose )?(?:on|running)|forgot to turn off|did not turn off|failed to turn off|left running)\b|(?:tub|hose|faucet|sink|water).{0,18}left (?:on|running)',
'mold':r'\b(?:mold|mildew|moisture)\b',
'fire':r'\bfire\b|\b(?:flames?|ablaze|ignit\w*|smoke damag\w*|smoke dmg|burned down|burnt down|burned to the ground)\b',
'combustion':r'\b(?:caught (?:on )?fire|catch fire|on fire|flames?|ablaze|ignit\w*|burned (?:down|to the ground)|burnt (?:down|to the ground)|(?:house|home|kitchen|garage|structure|dwelling|apartment|chimney|dryer|stove) fire)\b',
'fire_context':r'\b(?:fire (?:department|dept|alarm|station|sprinklers?|hydrants?|extinguisher|truck|pit|policy|coverage)|no fire|not a fire loss|prevented fire|fire was prevented|fireplace|gunfire|firearm)\b',
'electric':r'\b(?:electrical|wiring|wire[s]?|outlet|circuit|surge|power|motor|appliance|short(?:ed|age| circuit)?)\b',
'failure':r'\b(?:melt\w*|overheat\w*|shorted|shorting|short circuit|shortage|burnt out|burned out|burnt-out|burned-out|fail\w*|surge|outage|went out|smok\w*)\b',
'surge':r'\b(?:power surge|electrical surge|power outage|lightning)\b',
'wild':r'\bwild\s*fires?\b|\bwildland fire\b|\b(?:napa|camp|glass|carr|thomas|kincade|tubbs|dixie|eaton|palisades|woolsey|atlas|bobcat|sand|valley|butte|station|rim|caldor|angora|mendocino|north complex|lightning complex|holy|blue cut) (?:complex )?fire\b',
'brush':r'\b(?:brush|grass|forest|vegetation) fire\b',
'local':r'\b(?:backyard|back yard|yard|lawn|garden|campground|camping|fire pit)\b',
'wild_effect':r'\b(?:smoke|ash|soot|embers?|burn\w*|evacuat\w*|mandatory|uninhabitable|destroy\w*|hotel|loss of use|displaced)\b',
'fire_power':r'(?:fire|wildfire).{0,45}(?:caused|resulted in|due to).{0,25}(?:power outage|power failure|loss of power)|(?:power outage|power failure|loss of power).{0,45}(?:caused by|due to).{0,15}(?:the )?(?:wild)?fire',
'fire_wind':r'(?:wind\w*|gust\w*).{0,30}(?:generated|caused|created|produced) by (?:the )?(?:wild)?fire|(?:wild)?fire.{0,25}(?:generated|created|produced).{0,15}(?:wind|gust)',
'evac':r'\bevacuat\w*\b',
'theft':r'\b(?:stolen|stole|theft|burglary|burglarized|robbed|robbery|broken into|broke into|looted|looting|items taken)\b|\bbreak[ -]in\b(?! (?:the |a )?(?:pipe|line|hose|wall|water))',
'vandal':r'\b(?:vandali\w*|malicious|ransack\w*|graffiti|gunfire)\b|punched holes|intentional\w*.{0,20}damag\w*',
'tenant':r'\b(?:tenant\w*|evict\w*|renter\w*)\b',
'grow':r'\b(?:marijuana|grow house|grow operation)\b',
'lost_accidental':r'\b(?:lost|fell|dropped)\b.{0,35}\b(?:down (?:the |a )?(?:drain|shower)|overboard|into (?:the |a )?(?:lake|ocean|river))\b',
'tree':r'\b(?:trees?|branches?|limbs?)\b',
'fall':r'\b(?:fell|fallen|falling|fall|broke|broken|snapped|uproot\w*)\b',
'nonweather_tree':r'\b(?:roots?|root growth|rott\w*|decay\w*|dead tree|dead branch|diseased|natural shedding|no (?:extreme )?weather|cutting|cut down|trimming|tree work)\b',
'vehicle':r'\b(?:car|vehicle|truck|motorist|golf cart|automobile|driver)\b',
'vehicle_impact':r'\b(?:hit|struck|crash\w*|collid\w*|backed|ran into|drove into|rolled)\b',
'building':r'\b(?:home|house|property|fence|garage|wall|building|dwelling|mailbox|gate|shed|roof)\b',
'property_target':r'\b(?:home|house|fences?|garage|walls?|building|dwelling|mailbox|gate|shed|roof|patio|deck|carport|vehicle|cars?|windows?|power lines?|power pole|wiring|personal property|contents|furniture|barn|pool|solar panels?|belongings)\b',
'physical_property_damage':r'\b(?:damage|damaged|damaging|hit|struck|broke|broken|destroyed|crushed|landed|fell)\b.{0,45}\b(?:home|house|fences?|garage|walls?|building|dwelling|mailbox|gate|shed|roof|patio|deck|carport|vehicle|cars?|windows?|power lines?|power pole|wiring|personal property|contents|furniture|barn|pool|solar panels?|belongings)\b|\b(?:home|house|fences?|garage|walls?|building|dwelling|mailbox|gate|shed|roof|patio|deck|carport|vehicle|cars?|windows?|power lines?|power pole|wiring|personal property|contents|furniture|barn|pool|solar panels?|belongings)\b.{0,30}\b(?:damage|damaged|damaging|hit|struck|broke|broken|destroyed|crushed)\b',
'body_injury':r'\b(?:bodily injury|fractur\w*|injur\w*|hospital\w*|medical expenses|broken arm|broken leg|broke (?:her|his|their) (?:arm|leg|wrist|ankle)|slipped|tripped|dog bite|bitten)\b',
'mechanical_wind_damage':r'\b(?:blown|blew|tore|torn|rip\w*|struck|hit|knock\w*|lifted|dented|collapsed|fell|fallen|broke|broken)\b',
'animal':r'\b(?:bears?|raccoons?|rodents?|rats?|squirrels?|animals?|deer|woodpeckers?|beavers?|mice|mouse|skunks?)\b',
'handling':r'\b(?:dropped|spilled|accidentally washed|accidental(?:ly)?|in transit)\b',
'injury':r'\b(?:bitten|dog bite|slip\w*|trip\w*|fell through|injur\w*|bodily injury|claimant|lawsuit|sued|liable|liability)\b',
'neighbor':r'\bneighbou?rs?\b',
'correction':r'(?:claim|cause|loss).{0,35}(?:changed|reclassified|corrected) (?:to|from)|(?:later|subsequently).{0,25}(?:changed|reclassified|corrected)',
 'separate':r'\b(?:also|in addition|separate|another loss|unrelated)\b',
'nonwater_pipe':r'\b(?:gas (?:pipe|line|leak)|(?:wood )?stove pipe|chimney pipe|exhaust pipe|crack pipe|smoking pipe)\b',
'plumbing_break':r'\b(?:water|sewer|drain(?:age)?|plumbing|supply) (?:pipe|line|piping)\b.{0,32}\b(?:break\w*|bust\w*|broke\w*|ruptur\w*|leak\w*)\b|\b(?:break\w*|bust\w*|broke\w*|ruptur\w*|leak\w*)\b.{0,25}\b(?:drain(?:age)? line|sewer line|water line|toilet tank|water pipe|piping|plumbing|pipe)\b|\bpipe\b.{0,20}\b(?:bust\w*|break\w*)\b',
'plumbing_context_breakin':r'\b(?:pipe|water line|drain(?:age)? line|hose|plumbing)\s+break in\b|\bbreak in (?:the |a )?(?:shower drain\w*|toilet tank|pipe|water line|plumbing|slab|hose)\b',
'fixed_plumbing':r'\b(?:pipe between|plumbing from|under (?:the )?slab|in (?:the )?(?:wall|ceiling|floor)|behind the wall)\b',
'app_hose':r'\b(?:hose|line|connection|connector)\b.{0,25}\b(?:to|of|on|from|for) (?:the |a )?(?:pool pump|sump pump|water softener)\b|\b(?:pool pump|sump pump|water softener)\b.{0,18}\b(?:hose|line|connection|connector)\b',
'app_fill_failure':r'\b(?:washing machine|washer)\b.{0,45}\b(?:continued|kept|would not stop) (?:to fill|filling)\b|\b(?:dishwasher|washing machine|washer)\b.{0,120}\b(?:gasket|seal|valve)\w* (?:failed|broke|leaked)\b',
'food_loss':r'\b(?:freezer|refrigerator|fridge)\b.{0,40}\b(?:stopped working|went out|broke|failed|quit)\b.{0,60}\b(?:lost|loss of|spoiled|went bad|thawed)\b.{0,35}\b(?:food|meat|hog|beef|pork|groceries|freezer)\b',
'water_release':r'\b(?:aquarium|fish tank)\b.{0,35}\b(?:broke|burst|cracked|spilled|leaked)\b|\bwater\b.{0,25}\b(?:pouring|running) (?:out of|from) (?:a |the )?fire alarm\b',
'open_faucet':r'\bleft (?:the )?(?:sink |tub |bath |water )?(?:faucet|tap|water) (?:open|on|running)\b|\b(?:started|turned on) (?:the )?water\b.{0,90}\b(?:phone rang|left|walked away|fell asleep)\b.{0,100}\boverflow\w*\b',
'weather_uncertain':r'\b(?:unknown|unclear|unsure|not sure) (?:if|whether) (?:a |the )?storm\b|\bno (?:wind|storm|rain|weather)\b',
'weather_tree_explicit':r'\b(?:due to weather|weather[- ]related|ground (?:around (?:the )?tree )?was saturated|saturated (?:soil|ground)|soil saturation)\b',
'weather_roof_damage':r'\b(?:roof(?:ing)? (?:came off|was blown off|blew off)|shingles? (?:missing|blew off|came off)|missing shingles?)\b',
'roof_defect_explicit':r'\b(?:poor quality roof\w*|deferred maintenance|not patched correctly|improper patch\w*|faulty patch\w*|improper roof\w*|poor roof\w*|wear\s*[/ -]\s*tear|wear and tear|maintenance issues|faulty construction|lack of maintenance)\b',
'interior_water':r'\b(?:ceilings?|attic|carpet\w*|sheetrock|drywall|interior|bedroom|living room|kitchen|wall\w*|floor\w*)\b',
'explicit_rain_entry':r'\b(?:wind blew rain|rain (?:blew|came|got|entered|leaked|poured) (?:in|inside|into|through))\b',
'cold_break':r'\b(?:cold weather|freezing temperatures|extreme cold)\b.{0,40}\b(?:caus\w*|broke|break\w*|crack\w*|shatter\w*)\b',
'context_rain':r'\b(?:raining that day|raining at the time)\b',
'erosion_history':r'\b(?:creek|river|bank) erosion\b.{0,30}\b(?:from|after|since) floods? in (?:19|20)\d{2}\b',
'boat_impact':r'\bboat\b.{0,35}\b(?:hit|struck|collid\w*)\b|\bboat\b.{0,20}\b(?:tipped|capsized)\b',
'accidental_spill':r'\b(?:cleaner|windex|bleach|vinegar|paint|ink|dye|streamer\w*)\b.{0,55}\b(?:spilled|stain\w*|got wet)\b|\b(?:spilled|stain\w*)\b.{0,25}\b(?:cleaner|windex|bleach|vinegar|paint|ink|dye)\b',
'impact_object':r'\b(?:garage door|gate)\b.{0,40}\b(?:came down|fell|closed)\b.{0,35}\b(?:windshield|boat|vehicle|car|person)\b',
'impact_action':r'\b(?:drove|ran|crashed|rolled) (?:a |the |their |his |her )?(?:car|truck|vehicle) into\b|\b(?:vehicle|car|truck)\b.{0,35}\b(?:rolled|drove|ran|crashed)\b.{0,30}\binto\b',
'attempt_theft':r'\b(?:attempt\w* to steal|attempted theft|tried to steal|trying to steal|take (?:her|his|their|insured.s) personal belongings)\b',
'actor_animal':r'\b(?:bear|raccoon|animal|deer)\b.{0,20}\b(?:broke into|entered|got into|ran into)\b',
'criminal_context':r'\b(?:shots (?:fire[ds]?|fired)|gun shots|gunshots|standoff (?:with|w/) police|held hostage)\b',
'historical_fire':r'\b(?:had a (?:house|home|garage) fire and since|after (?:the |a )?fire.{0,40}(?:stole|stolen|looted|burglary))\b',
'fire_context_extra':r'\b(?:fire place|fire plc|fire hazard|fire risk|fire prevention|fire drill|fire alarm|fire department|shots fire[ds]?)\b',
'electrical_storm':r'\b(?:electrical|lightning|thunder) storm\b.{0,35}\b(?:damag\w*|dmg\w*|surge|short\w*|burn\w*)\b',
'fire_secondary_storm':r'\b(?:lightning (?:struck|hit)|thunderstorm caused flooding)\b',
'wildfire_roof':r'\b(?:holes|damage|damaged|burn\w*)\b.{0,50}\b(?:roof|home|house)\b.{0,35}\b(?:from|due to|by)\b.{0,20}\b(?:wildfire|camp fire|[a-z]+ fire)\b|\b(?:roof|home|house)\b.{0,45}\b(?:from|due to|by)\b.{0,20}\b(?:wildfire|camp fire|[a-z]+ fire)\b',
'wildfire_wind_direct':r'\b(?:wildfire|wild fire|fire) (?:caused|generated|created|produced) (?:a |the )?(?:tornado|winds?|gusts?)\b',
'wildfire_power_context':r'\b(?:power went out|power outage|power failure|loss of power)\b',
'prior_water_storm':r'\b(?:water damage from (?:the |a )?storm|storm water damage)\b',
'fence_down':r'\bfence\b.{0,10}\b(?:down|fell|broken)\b',
'loss_misplaced':r'\b(?:fell out|dropped|misplaced|lost)\b.{0,100}\b(?:presumed stolen|assume\w* stolen|believe\w* stolen)\b',
'source_other_panel':r'\blost power\b.{0,90}\bpanel\b.{0,25}\b(?:replaced|replace\w*|replacement)\b',
'tree_equipment_impact':r'\b(?:tree|branch|limb)\b.{0,35}\b(?:fell|falling|fallen|broke|snapped)\b.{0,25}\b(?:damag\w*|crush\w*|hit|struck|onto|on)\b.{0,30}\b(?:heating|air condition\w*|hvac|ac unit|a/c|heat pump|equipment)\b',
'property_damage_strict':r'\b(?:damag\w*|destroy\w*|broke\w*|crush\w*|shatter\w*|dented|scratched)\b.{0,12}\b(?:to |the |a |his |her |their |insured.s |claimant.s |clmt.s )?(?:car|vehicle|truck|fence|garage|roof|wall|window|house|home|property|building|dwelling|gate|shed|pool|personal property|contents)\b|\b(?:car|vehicle|truck|fence|garage|roof|wall|window|house|home|property|building|dwelling|gate|shed|pool|contents)\b.{0,12}\b(?:was |were |is |got )?(?:damaged|destroyed|broken|crushed|shattered|dented|scratched)\b',

}
patterns={k:re.compile(v,re.I) for k,v in patterns.items()}
def h(k,d):return bool(patterns[k].search(d))
def unique_paid(s,b):
 # A larger exact payment is not sufficient when both positive amounts
 # fall on the same side of every approved cutoff. Preserve those ties.
 q=sorted([(s['paid'][k],k) for k in b],reverse=True)
 if not q or q[0][0]<=0:return ''
 if len(q)==1 or q[1][0]<=0:return q[0][1]
 return q[0][1] if any(q[1][0]<=cutoff<q[0][0] for cutoff in (1000,10000,100000)) else ''
# E5 corroborated incident name/year evidence, not claim identifiers.
EVENT_NAMES={1999:r'rinn?con',2004:r'pleasant valley (?:brush )?',2007:r'malibu',2008:r"(?:hamilton(?:['`\u2019]s)?|humb[oa]l[dt]+)",2010:r'crown',2013:r'silver|mountain',2017:r'alamo|detwiler',2018:r'ferguson|klamathon|stoll',2019:r'hill',2020:r'creek|blue ridge|soledad',2021:r'knp complex',2023:r'quarry',2024:r'line'}
EVENT_RX={y:re.compile(r'\b(?:'+n+r')\s*fires?\b',re.I) for y,n in EVENT_NAMES.items()}
APP=r'(?:dishwasher|washing machine|washer(?: machine)?|refrigerator|refrigator|fridge|freezer|(?:hot )?water heater|hot water tank|ice[ -]?maker|garbage disposal|air condition(?:er|ing)(?: unit)?|hvac|a/c(?: unit)?|ac unit|swamp cooler|water softener|pool pump|pool motor|sump pump)'
FAIL=r'(?:leak\w*|burst|broke\w*|fail\w*|malfunction\w*|overflow\w*|overfill\w*|disconnect\w*|blew up|went out|quit|stopped working)'
APP_ORIGIN=re.compile(r'\b'+APP+r'(?:\s+in (?:the |a )?(?:garage|kitchen|basement|attic|laundry room))?\s+(?:(?:has|had|is|was|started|began|sprang|developed|caused|apparently|suddenly|itself|water|a)\s+){0,4}'+FAIL+r'\b|\b(?:leak\w*|water|flood\w*|failure)\s+(?:(?:due to|coming|came|originat\w*|result\w*)\s+){0,2}(?:from|in|of)\s+(?:the |a |insd.s |insured.s )?'+APP+r'\b(?!\s+(?:pipe|plumbing|supply pipe|shut ?off|angle))|\b'+APP+r'\s+(?:(?:water|supply|fill|drain|discharge|vent|flex|inlet|outlet|rubber|plastic|ice maker)\s+){0,3}(?:hose|line|connection|connector|valve|seal|gasket|coil|pump|tank|filter)\w*\b.{0,25}\b'+FAIL+r'\b|\b(?:hose|flex line|connector|connection|line|valve|seal|gasket|coil)\w*\b.{0,20}\b(?:connected to|attache[ds] to|connects to|on|of|from|to)\s+(?:the |a )?'+APP+r'\b.{0,45}\b'+FAIL+r'\b|\b'+FAIL+r'\b.{0,30}\b(?:hose|flex line|connector|connection|valve|seal|gasket|coil)\w*\b.{0,22}\b(?:on|of|from|to|connected to)\s+(?:the |a )?'+APP+r'\b|\b'+APP+r'\s+(?:water )?leak\b|\b(?:leak\w*|burst|broken)\s+(?:of |from |in )?(?:the |a )?'+APP+r'\b',re.I)
AMB_APP=re.compile(r'\b(?:slab leak|angle (?:valve|stop)|shut[ -]?off valve|(?:water )?service line|fixed plumbing|copper pipe|pipe between|pipe in between|drain ?pipe|pipes? (?:in|under|behind|above|near|next to) (?:the |a )?(?:wall|ceiling|floor|slab|garage ceiling)|plumber.{0,50}(?:leak|pipe).{0,20}(?:in|inside) (?:the )?wall|(?:possible|potential|suspect\w*|unsure of|unknown)\s+(?:(?:a|the|source of|leak in|leak from|water leak from|leak at|leak near)\s+){0,3}(?:'+APP+r'|slab leak)|(?:may|might) have (?:started|come|originated) from (?:the |a )?'+APP+r'|'+APP+r'.{0,35}(?:possible slab leak|source (?:is )?unknown)|'+APP+r'\s+(?:in (?:the )?\w+\s+)?(?:water |supply |feed |drain )?pipe\b|pipe (?:from|to|for) (?:the |a )?'+APP+r'|(?:leak|line|valve|tube|water leak)\s+(?:behind|near|beside|next to|around|under)\s+(?:the |a )?'+APP+r'|(?:water damage|leak)\b.{0,15}\b(?:around|behind|under) (?:the |a )?'+APP+r'|(?:water )?line\b.{0,15}\bclog\w*|(?:pipe leak|pipe burst)\b.{0,130}\b(?:also|separate)\b.{0,50}\b'+APP+r')',re.I)
ATTACHED_EXPLICIT=re.compile(r'\b(?:hose|line|connection|connector)\b.{0,35}\b(?:connected to|connects to|attached to|directly attached to)\s+(?:the |a )?'+APP+r'\b',re.I)
APP_ORIGIN_EXTRA=re.compile(r'\b'+APP+r'\b(?:\s+(?:in|on|under|at) (?:the |a )?(?:\w+\s+){1,4})?\s*(?:(?:has|had|is|was|been|that|started|began|kept|a|leaking|failing)\s+){0,5}'+FAIL+r'\b|\b(?:leak\w*|water leak\w*|water)\b.{0,18}\b(?:from|out of|in) (?:the |a )?'+APP+r'\b|\b(?:hose|valve|coil|condenser pan|relief valve|manifold|filter|pump|gasket|seal|discharge hose|vent hose|condensation line|flex line)\b.{0,30}\b(?:in|of|on|from|to|connected to|connects) (?:the |a )?'+APP+r'\b.{0,35}\b'+FAIL+r'\b|\b'+APP+r'\s+(?:ice machine|condenser pan|relief valve|manifold|filter|pump|gasket|seal|condensation line|waterline|hose)\b.{0,25}\b'+FAIL+r'\b|\b(?:hose|line|pump|filter|seal|valve)\b.{0,30}\b'+FAIL+r'\b.{0,25}\b(?:on|from|of|to|in) (?:the |a )?'+APP+r'\b|\b(?:leak\w*|broken|burst)\b.{0,18}\b(?:hose|pump|gasket|seal|valve|line)\b.{0,25}\b(?:in|of|on|from|to) (?:the |a )?'+APP+r'\b|\b(?:hose|water line)\b.{0,30}\b(?:carries cold water to|connects|connected to|hooked up to)\b.{0,15}'+APP+r'\b|\bpipe in (?:the |a )?'+APP+r'\b.{0,20}\b'+FAIL+r'\b',re.I)
LOCAL_FIRE=re.compile(r'\b(?:electrical fire|(?:house|home|kitchen|garage|structure|dwelling|apartment|chimney|dryer|stove|basement|bedroom|laundry room|building) fire|fire (?:in|at|inside|started in|started at|originated in) (?:the |a |his |her |their |insured.s |insd.s |neighbor.s )*(?:house|home|kitchen|garage|structure|dwelling|apartment|chimney|dryer|stove|basement|bedroom|laundry room|building|residence|electrical box)|(?:fire|flames?) (?:started|originated) (?:on|in|at) (?:the |a |his |her |their )*(?:left side of the building|attached garage|residence|porch|deck|trash can)|(?:candle|fireworks|power tools|mowing the lawn|mowing the pasture|mower caught on fire|barbecue|bbq|grill|lawn mower caught on fire|burning weeds|burn back his weeds|burning grass around deck)|(?:back porch|single bush|bush|shrubs?|tree in insd front yard|palm trees|stove|garage|house|home|deck|mower) (?:caught|catches) (?:on )?fire|grass fire in the back ?yard|started in (?:an? |the )?attached garage|weeds near the barn|(?:fire|burn\w*) (?:to|in) bush outside|kids started fire to grass|tractor backfired|stored (?:dried )?(?:palm tree leaves|brush)|tree caught fire behind the property)\b',re.I)
VEG_ORIGIN=re.compile(r'\b(?:grass|brush|field|vegetation|forest|wild\s*land) fires?\b|\b(?:set fire to grass|field behind.{0,35}burnt|fire in the gully)\b|\bfires? (?:in|from|started in|started on|escalated from|behind home in) (?:the |a |nearby |vacant )*(?:field|freeway|hill|river|embankment|vacant lot)\b|\b(?:field|vacant lot|tall grass)\b.{0,55}\b(?:caught on fire|on fire|starting a fire|fire spread)\b|\b(?:fire started|fire behind|fire escalated)\b.{0,55}\b(?:field|freeway|hill|tall grass)\b|\b(?:powerline down|illegal burn)\b.{0,80}\b(?:fire|fence|evacuat\w*)\b',re.I)
WILD_EXPLICIT=re.compile(r'\b(?:wild\s*fires?|wilfdfires|wild\s*land fires?|forest fires?)\b|\bgrass fire\b.{0,25}\b(?:jumped|crossed) (?:the )?(?:hwy|highway)\b|\b(?:vegetation burned|brush fire)\b.{0,70}\b(?:heavy smoke and ash|power outage)\b',re.I)
REAL_FIRE=re.compile(r'\b(?:electrical fire|fire in an electrical box|fire to (?:the )?roof caused|(?:garage|kitchen|laundry room|house|home|building|structure|bedroom|roof)\b.{0,28}\b(?:completely burned|burned down|burned|burnt|caught (?:on )?fire)|(?:chimney|stove|dryer) fire|(?:wiring|electrical box|stove|dryer|outlet|motor)\b.{0,30}\b(?:caught (?:on )?fire|ignited)|fire department responded to smoke)\b',re.I)
EXTINGUISH=re.compile(r'\b(?:putting (?:the )?fire out|put out (?:the )?fire|extinguish\w*|fire[- ]?fighting|fire department responded|water (?:from|used (?:to|by)) (?:the )?fire)\b',re.I)
LIGHTNING_FIRE=re.compile(r'\b(?:lightning|lightening)\b.{0,55}\b(?:caused|started|ignited|set)\b.{0,25}\bfire\b|\bfire\b.{0,35}\b(?:caused by|due to|from)\s+(?:a |the )?(?:lightning|lightening)\b',re.I)
# Work on claim-level metadata and independently reconstructed original row sets.


def _refine_storm_cat_fire(d, storm_water, combustion, real_fire):
    """Resolve residual storm-CAT Fire candidates using initiating cause."""
    if storm_water and re.search(r'\b(?:window|roof|skylight|siding|exterior)\b.{0,30}\bleak\w*\b.{0,45}\b(?:caus\w*|result\w* in|led to)\b.{0,25}\belectrical fire\b', d):
        return 'Water Weather'
    if re.search(r'\bpower ?lines?\b.{0,65}\b(?:due to|because of|caused by) (?:the )?(?:weather|wind\w*|storms?)\b.{0,65}\b(?:snap\w*|break\w*|broke|downed)\b', d) and re.search(r'\b(?:outage|loss of power|power failure)\b', d):
        return 'Non-Water Storm'
    if not (combustion or real_fire) and re.search(r'\b(?:circuit breaker|breaker switch|main switch|electrical switch)\b.{0,35}\b(?:burned|burnt|scorched)\b', d) and re.search(r'\bno (?:physical |property )?damage to (?:the )?(?:home|house|dwelling|building|property)\b', d):
        return 'Other'
    return 'Fire'


def _classify_evidence(x):
    """Apply approved causal rules to row evidence with actual dollar amounts."""
    meta = x.drop_duplicates("claim_id").set_index("claim_id").sort_index()
    source=defaultdict(lambda:{'orig':set(),'base':set(),'cause':set(),'groups':set(),'cc':set(),'paid':defaultdict(int),'activity':set(),'interest':defaultdict(bool)})
    cols=['claim_id','iso_peril','underlying','cause_of_loss','cause_group','loss_cause_cc_only','loss_paid','loss_incurred']
    for cid,iso,base,cause,group,cc,paid,inc in x[cols].itertuples(index=False,name=None):
     s=source[cid];s['orig'].add(iso);s['base'].add(base);s['cause'].add(cause);s['groups'].add(group);s['cc'].add(cc)
     s['paid'][base]=max(s['paid'][base],paid)
     s.setdefault('neg_inc',set())
     if inc<0:s['neg_inc'].add(base)
     if paid!=0 or inc!=0:
      s['activity'].add(base)
      s['interest'][group]=True
    out=[]
    for row in meta.reset_index().itertuples(index=False):
     cid=row.claim_id;s=source[cid];orig=s['orig'];base=s['base']&physical;cause=s['cause'];d=' '.join(str(row.claim_desc or '').lower().split());event=str(row.catastrophe_description or '').lower()
     # Low-cost short-circuit evidence. No ID is used in predicates.
     water=h('water',d);damage=h('damage',d);no_damage=h('no_damage',d);leak=h('leak',d);no_leak=h('no_leak',d);pipe=h('pipe',d);roof=h('roof',d);defect=h('defect',d);rain=h('rain',d);wind=h('wind',d);snow=h('snow',d);freeze=bool(re.search(r'\b(?:frozen|froze|freez(?:e|es|ing)|extreme cold|cold weather)\b',d)) and not h('nonweather_freeze',d)
     source_water=bool(cause&{'Water','1st P Mold','Mold PD'});source_storm='Storm' in cause or 'Storm' in s['cc'];source_fire=bool(cause&{'Fire','Explosion'});source_theft=bool(cause&{'Theft','Burglary','Robbery','Vandalism, Malicious Mischief'});source_named=source_water or source_storm or source_fire or source_theft
     nonwater_pipe=h('nonwater_pipe',d) or h('gas',d) or (bool(re.search(r'\b(?:wood burning stove|wood stove|chimney|flue)\b.{0,45}\bpipe\b',d)) and not re.search(r'\b(?:water pipe|water line|plumbing|supply line)\b',d))
     pipe_fail=(pipe and h('pipe_fail',d) or h('plumbing_break',d) or bool(re.search(r'\b(?:pipe|piping|water line)\b.{0,15}\bsnapp\w*\b',d))) and not no_leak and not nonwater_pipe
     qual_leak=(leak or pipe_fail) and not no_leak and not nonwater_pipe and (source_water or pipe or roof or (water and (damage or 'water' in d)))
     app=h('app',d); attached=h('app_line',d) or h('app_hose',d); fixed=pipe and (h('fixed_plumbing',d) or (h('fixed',d) and not attached))
     app_direct=app and not fixed and not no_leak and ((h('app_fail',d) or (attached and (leak or h('impact',d))) or h('app_fill_failure',d)) and ((water and (h('consequence',d) or h('app_fill_failure',d)) and not no_damage) or (h('food',d) and h('spoil',d)) or (attached and h('consequence',d))) or h('food_loss',d))
     # E5 B2: affirmative appliance-origin evidence, not proximity.
     explicit_fixed=bool(re.search(r'\b(?:slab leak|under (?:the )?slab|plumbing from|pipe under (?:the )?(?:kitchen|bathroom) sink|angle (?:valve|stop)|shut[ -]?off valve|drain ?pipe)\b',d))
     uncertain_source=bool(re.search(r'\b(?:either|possibly|may possibly be|may be|might be|suspect\w*|believe\w*|possible)\b.{0,38}\b(?:leak\w*|behind|from|heating and air condition\w*)\b.{0,30}'+APP+r'\b|\b(?:possible|possibly)\s+(?:heating and )?'+APP+r'\b|\b(?:believe\w*|suspect\w*)\s+(?:the )?(?:leak\w* )?(?:behind|under|around) (?:the |a )?'+APP+r'\b|\b(?:pipe|piping) (?:to|from) (?:the |a |his |her |their |insured.s |insd.s )?'+APP+r'\b|\b'+APP+r'\b.{0,35}\b(?:had a leaky pipe|leaky pipe|pipe broke|pipe burst)\b|\bvalve from (?:the )?water line to\b|\b(?:filter|pump|hose|line)\b.{0,90}\b(?:also|separate)\b.{0,40}\b(?:water valve|pipe leak|pipe broke)\b',d))
     fixed_near_app=bool(re.search(r'\b(?:pipes?|piping|water (?:line|pipe)|supply line|plumbing)\b.{0,18}\b(?:behind|near|beside|next to|under|inside (?:the )?wall behind|in (?:the )?wall behind)\s+(?:the |a |his |her |their |insd.s |insured.s )?'+APP+r'\b|\b(?:pipe|water line|supply line|plumbing)\b.{0,65}\b(?:in the wall|inside the wall|in the ceiling|under the floor|under slab)\b|\b(?:something|unknown source)\b.{0,20}\b(?:burst|leak\w*|broke)\b.{0,16}\b(?:near|behind|around|under)\s+(?:the |a )?'+APP+r'\b|\b(?:possible pipe break|leak from possible pipe)\b|\bwater leak under (?:the )?floor from (?:the |a )?'+APP+r'\b',d))
     app_ambiguous=explicit_fixed or fixed_near_app or uncertain_source or (bool(AMB_APP.search(d)) and not bool(ATTACHED_EXPLICIT.search(d)))
     strict_app=bool(APP_ORIGIN.search(d) or APP_ORIGIN_EXTRA.search(d) or ATTACHED_EXPLICIT.search(d) or h('app_fill_failure',d) or h('food_loss',d) or re.search(r'\b'+APP+r'\b.{0,18}\b(?:causing slow damage by a slow leak|failing and leaking|is leaking|has been leaking)\b|\b(?:ran|started|turned on) (?:his |her |their |the )?'+APP+r'\b.{0,45}\b(?:is leaking|was leaking|leaked)\b|\b(?:moved|pulled out) (?:the |a )?'+APP+r'\b.{0,35}\b(?:tore|broke|damaged|disconnected) (?:the |a )?hose\b|\b(?:hooked up|connected|attached) (?:a |the )?(?:water )?line to (?:a |the |new )*'+APP+r'\b',d)) and not app_ambiguous
     app_direct=(app_direct and (strict_app or not (qual_leak or pipe_fail or leak))) or (app and strict_app and 'Leak/Burst' in base and not no_damage and not no_leak and water and (h('consequence',d) or damage))
     running=h('running',d) or h('open_faucet',d);backup=h('drain',d) and (h('back',d) or ('toilet' in d and h('overflow',d) and not h('fixture_valve',d))) and not running and not app_direct
     defect_explicit=h('roof_defect_explicit',d);defect=defect or defect_explicit
     rain=rain and not h('context_rain',d) and not bool(re.search(r'\b(?:water|flood\w*|toilet|pipe|upstairs|bath)\b.{0,100}\brain(?:ed|ing)\b.{0,30}\b(?:down|into|through|floor|ceiling|room)\b',d));weather_uncertain=h('weather_uncertain',d);spill=h('accidental_spill',d);release=h('water_release',d)
     flood=h('flood',d) and not h('boat_impact',d);mud=h('mud',d);mold=h('mold',d);storm_water=(water or (rain and h('interior_water',d)) or h('explicit_rain_entry',d)) and not weather_uncertain and not spill and not release and (rain or ('storm' in d and not ('no storm' in d)) or (roof and source_storm and not defect)) and not (pipe_fail or app_direct or backup or running)
     if defect_explicit and not rain:storm_water=False
     freeze_water=(freeze and (pipe_fail or qual_leak or (water and pipe))) or h('melt_snow',d) or h('cold_break',d);snow_load=snow and h('load',d) and not freeze_water
     weather_event=('storm' in event or 'atmospheric river' in event or 'freeze' in event) and 'fire' not in event
     tree=h('tree',d);tree_fall=tree and h('fall',d);tree_impact=tree_fall and (h('physical_property_damage',d) or h('tree_equipment_impact',d)) and not no_damage;tree_nonweather=tree and h('nonweather_tree',d)
     vehicle=(h('vehicle',d) and h('vehicle_impact',d) and h('property_target',d)) or h('impact_action',d) or h('impact_object',d) or h('boat_impact',d) or bool(re.search(r'\b(?:vehicle|car|truck)\b.{0,90}\b(?:traveled|travelled|drove|ran)\b.{0,80}\binto (?:the |a )?(?:living room|house|home|garage|residence|building)\b',d));animal=h('animal',d) and damage or h('actor_animal',d)
     weather_tree=tree_fall and (tree_impact or source_storm) and (wind or weather_event or h('weather_tree_explicit',d) or (source_storm and (not tree_nonweather or ('uproot' in d) or ('roots ripped' in d)))) and not vehicle and not no_damage and not (tree_nonweather and not (wind or weather_event or h('weather_tree_explicit',d) or ('uproot' in d) or (source_storm and 'roots ripped' in d)))
     nonweather_impact=((tree_impact and not weather_tree) or vehicle or animal or (tree_nonweather and damage)) and not no_damage and not pipe_fail and not app_direct and not backup
     storm_impact=(wind and h('impact',d) and (not storm_water or h('mechanical_wind_damage',d)) and not h('explicit_rain_entry',d)) or weather_tree or snow_load or (wind and h('weather_roof_damage',d)) or bool(re.search(r'\b(?:wind\w* (?:blew|tore|ripped) (?:off |the )?(?:shingles?|roof\w*)|hail (?:damaged|broke|cracked) (?:the )?(?:roof\w*|skylight|shingles?))\b',d)) or h('electrical_storm',d)
     surge=h('surge',d) and (wind or 'storm' in d or source_storm)
     electric=h('electric',d) and h('failure',d)
     # Remove contextual phrases, not every mention of an actual event in the same narrative.
     fire_text=patterns['fire_context'].sub(' ',patterns['fire_context_extra'].sub(' ',d))
     actual_fire=bool(re.search(r'\b(?:fire (?:damage|damaged|occurred|started|broke out|burnt|burned|spread|inside|in the|in garage)|(?:started|extinguished|put out|fighting|fight|caused) (?:a |the )?fire|(?:embers?|ambers?)\b.{0,35}\b(?:burn\w*|damag\w*))\b',fire_text))
     combustion=h('combustion',fire_text) or actual_fire or (h('fire',fire_text) and not electric and not h('evac',d))
     if source_fire and not electric and re.search(r'\b(?:burned|burnt|burning|burn marks?|combust(?:ed|ion)|smoke|embers?|ambers?)\b',fire_text) and not h('historical_fire',d):combustion=True
     if h('historical_fire',d) or h('electrical_storm',d):combustion=False
     if source_fire and re.search(r'\bsmoke\b.{0,25}\b(?:and water|& water|damage|dmg)\b',d) and not electric:combustion=True
     event_fire=row.catastrophe=='Yes' and 'fire' in event; named_event=bool(EVENT_RX.get(row.a_year) and EVENT_RX[row.a_year].search(d)); explicit_wild=bool(WILD_EXPLICIT.search(d)) or h('wild',d) or named_event
     if 'camp fire' in d and h('local',d) and not event_fire:explicit_wild=False
     wild_context=event_fire or explicit_wild;wild_effect=h('wild_effect',d);postfire=event_fire and ('mudslide' in event or 'burn area' in event or 'debris flow' in event)
     theft=(h('theft',d) or h('attempt_theft',d)) and not h('plumbing_context_breakin',d) and not h('actor_animal',d) and not h('loss_misplaced',d);vandal=h('vandal',d) or h('criminal_context',d) or (h('tenant',d) and (h('grow',d) and source_theft or re.search(r'\btenant\w* (?:destroyed|trashed|ransacked)\b',d)))
     taking=theft or vandal
     linked_fire_power=h('fire_power',d) or (wild_context and h('wildfire_power_context',d) and bool(re.search(r'\b(?:smoke|ash|evacuat\w*)\b',d)))
     linked_fire_wind=h('fire_wind',d) or h('wildfire_wind_direct',d);linked_fire_roof=wild_context and h('wildfire_roof',d)
     independent_app=app_direct and not linked_fire_power;independent_wind=wind and storm_impact and not linked_fire_wind
     independent_water=pipe_fail and not h('fire_power',d)
     independent_theft=theft and not h('combustion',d)
     R={f'R{i:02d}':'' for i in range(1,10)}
     if storm_water:R['R01']='Water Weather'
     elif roof and (water or leak) and defect and not pipe_fail and not app_direct:R['R01']='Water NW'
     if freeze_water:R['R02']='Water Weather'
     elif snow_load:R['R02']='Non-Water Storm'
     if flood:R['R03']='Leak/Burst' if pipe_fail and mud else 'Water Weather' if not pipe_fail else ''
     if storm_impact or surge:R['R04']='Non-Water Storm'
     elif nonweather_impact or spill:R['R04']='Other Property Damage'
     if app_direct:R['R05']='Breakdown'
     elif backup:R['R05']='Backup'
     elif running:R['R05']='Water NW'
     elif release:R['R05']='Water NW'
     elif pipe_fail or qual_leak:R['R05']='Leak/Burst'
     elif mold and not storm_water:R['R05']='Water NW'
     elif water and (source_water or damage) and not no_damage and not no_leak and not spill and not nonwater_pipe and not (base&{'Leak/Burst','Backup','Breakdown'}) and not (storm_water or freeze_water or flood):R['R05']='Water NW'
     if taking:R['R06']='Theft/Vandalism'
     elif h('lost_accidental',d) or h('loss_misplaced',d):R['R06']='Other'
     elif h('handling',d) and damage and not water and not no_damage:R['R06']='Other Property Damage'
     if wild_context and (postfire or linked_fire_power or linked_fire_wind or linked_fire_roof or wild_effect or source_fire or ('Fire' in base) or (event_fire and damage)) and not (independent_theft or independent_app or independent_water or (independent_wind and not wild_effect)):
      R['R07']='Wildfire'
     elif combustion and not wild_context:R['R07']='Fire'
     elif electric:R['R07']='Non-Water Storm' if surge else 'Breakdown'
     third='3rd Party Casualty' in s['groups'];first='1st Party Property' in s['groups'];liability=third or 'Liability' in orig
     if liability:R['R08']='Liability'
     body_only=(h('body_injury',d) or bool(cause&{'Bodily Injury','Medical Payments','WC -Indemnity','WC-Med'})) and not h('physical_property_damage',d)
     if not source_named and damage and not no_damage and not body_only and not ((water and not no_leak) or wind or snow or taking or combustion or wild_context or app or electric) and (not base or base=={'Breakdown'}):R['R09']='Other Property Damage'
     if body_only:
      for k in ('R04','R06','R09'):
       if R[k]=='Other Property Damage':R[k]=''
     candidates={v for k,v in R.items() if k!='R08' and v};st=''; paid=unique_paid(s,base); active=base&s['activity'];activity=next(iter(active)) if len(active)==1 else ''
     # Resolve documented coherent causal chains, not arbitrary unrelated priority.
     if postfire or linked_fire_roof or (wild_context and linked_fire_wind):candidates={'Wildfire'}
     elif wild_context and linked_fire_power and not independent_theft:candidates={'Wildfire'}
     elif 'Wildfire' in candidates and not (independent_theft or independent_app or independent_water or (independent_wind and paid in storm and not h('fire_wind',d))):
      candidates-={'Fire','Other Property Damage','Non-Water Storm','Water Weather','Breakdown','Water NW','Leak/Burst'}
     if wild_context and independent_theft and not (pipe_fail or app_direct):candidates={'Theft/Vandalism'}
     if wild_context and independent_app and not theft:candidates-={'Wildfire','Fire','Leak/Burst','Water NW'}
     if wild_context and independent_wind and not linked_fire_wind and (paid in storm or (orig=={'Non-Water Storm'} and 'Non-Water Storm' in base and s['paid']['Non-Water Storm']>0)) and not re.search(r'\b(?:smoke|ash|burn\w*|embers?)\b',d):candidates={'Non-Water Storm'}
     if freeze_water:candidates-={'Leak/Burst','Water NW','Backup','Breakdown','Non-Water Storm'}
     if snow_load:candidates.discard('Water Weather');candidates.discard('Water NW')
     if storm_water and not (pipe_fail or app_direct or backup or freeze_water):
      candidates-={'Leak/Burst','Water NW'}
      if not storm_impact:candidates.discard('Non-Water Storm')
     if storm_impact and not (pipe_fail or app_direct or backup or freeze_water) and ('Non-Water Storm' in candidates):candidates-={'Water Weather','Water NW','Leak/Burst'}
     if roof and defect and not rain and not pipe_fail and not app_direct and not (linked_fire_roof or postfire):candidates.discard('Leak/Burst');candidates.discard('Water Weather')
     if app_direct and not freeze_water:candidates-={'Leak/Burst','Water NW'}
     if backup and not freeze_water:candidates-={'Leak/Burst','Water NW'}
     if running:candidates-={'Leak/Burst','Backup'}
     if release and not taking:candidates={'Water NW'}
     if nonwater_pipe and not pipe_fail:candidates.discard('Leak/Burst')
     if (vehicle or h('actor_animal',d) or spill) and not taking and not pipe_fail and not app_direct and not wild_context:
      if not (combustion and not vehicle):candidates={'Other Property Damage'}
     if weather_tree and not pipe_fail and not app_direct and not taking:candidates.discard('Other Property Damage')
     if h('electrical_storm',d):candidates={'Non-Water Storm'}
     if h('fire_secondary_storm',d) and len(base&storm)==1 and not wild_context:candidates=set(base&storm)
     if combustion and not wild_context and not taking and not h('fire_secondary_storm',d) and re.search(r'\b(?:circuit box|electrical panel|wiring)\b.{0,55}\b(?:catch fire|caught fire|ignit\w*)\b',d):candidates={'Fire'}
     if taking and not combustion and not pipe_fail and not app_direct and not (water and not no_leak and bool(base&mw)):candidates.discard('Other Property Damage')
     if h('loss_misplaced',d):candidates={'Other'}
     if nonwater_pipe and not pipe_fail and not candidates and 'Leak/Burst' in base:candidates={'Other'}
     if nonweather_impact and not taking and not (weather_tree or combustion or wild_context or pipe_fail or app_direct or backup):candidates-={'Breakdown','Theft/Vandalism'}
     if electric and not combustion and activity=='Fire' and 'Breakdown' in base and not wild_context:
      candidates.discard('Breakdown');candidates.add('Fire')
     if combustion and not wild_context and 'Fire' in candidates and paid=='Fire' and not (storm_impact and surge):candidates.discard('Theft/Vandalism');candidates.discard('Breakdown')
     if combustion and not wild_context and paid=='Theft/Vandalism' and (source_theft or h('tenant',d) and re.search(r'\b(?:set a fire|set fire|additional damage)\b',d)) and (taking or 'Theft/Vandalism' in base):candidates={'Theft/Vandalism'}
     # Preserve explicit source-supported weather water for sparse interior losses. Contrary initiating mechanisms block this fallback.
     sparse_weather=source_storm and not (weather_uncertain or defect or pipe_fail or qual_leak and not roof or app_direct or backup or running or release or spill or taking or combustion or nonweather_impact or freeze_water or snow_load or storm_impact or wind or flood or wild_context)
     if sparse_weather and (water or h('interior_water',d)) and (base=={'Water Weather'} or paid in storm and bool(base&{'Water NW','Leak/Burst'})) and not h('fence_down',d):
      if base=={'Water Weather'} or paid=='Water Weather' or paid=='Non-Water Storm' and h('interior_water',d) and 'Water' in cause:candidates={'Water Weather'}
     if source_storm and h('fence_down',d) and base=={'Theft/Vandalism'} and not taking:candidates={'Non-Water Storm'}
     if source_storm and base=={'Water Weather'} and h('prior_water_storm',d) and not taking:candidates={'Water Weather'}
     if source_storm and 'Water Weather' in base and paid=='Water Weather' and roof and water and not defect_explicit and not pipe_fail and not app_direct and not taking and not wild_context and not storm_impact and not freeze_water and not flood:candidates={'Water Weather'}
     if h('tenant',d) and re.search(r'\bevicted\b|\beviction\b',d) and source_theft and 'Theft/Vandalism' in base and paid=='Theft/Vandalism' and (base-{'Theft/Vandalism'}) <= s['neg_inc'] and len(base)>1:
      candidates={'Theft/Vandalism'}
     if base=={'Non-Water Storm'} and source_storm and re.search(r'\bstorm damage to (?:the )?roof\b',d) and not water and not app_direct and not taking and not wild_context:candidates={'Non-Water Storm'}
     if h('source_other_panel',d) and 'Other Property' in s['cc'] and base=={'Theft/Vandalism'} and not taking:candidates={'Other Property Damage'}
     if h('erosion_history',d) and orig=={'Other'}:candidates={'Other'}
     if h('fire_context_extra',d) and not combustion and not wild_context and base=={'Fire'} and not candidates and (not source_fire or re.search(r'\b(?:fire hazard|fire risk|rusted out)\b',d)):candidates={'Other'}
     if h('correction',d) and paid:
      candidates={paid}
     # Separate loss mechanisms: even one paid group may not resolve both.
     dual=theft and water and bool(base&mw) and 'Theft/Vandalism' in base and (damage or pipe_fail or qual_leak) and not vandal
     separate_fence_water=h('fence_down',d) and water and bool(base&storm) and bool(base&mw) and not (wind or rain or freeze_water or storm_water or paid)
     if (dual or separate_fence_water) and not h('correction',d):st='Other'
     if not st and len(candidates)==1:
      st=next(iter(candidates))
      if st=='Water NW' and not (mold or running or release or (roof and defect)) and len(base&{'Leak/Burst','Backup'})==1:st=next(iter(base&{'Leak/Burst','Backup'}))
     elif not st and len(candidates)>1:
      if activity and activity in candidates and not h('separate',d):st=activity
      elif paid and paid in candidates and len({M.get(v,v) for v in candidates})==1 and not h('separate',d):st=paid
      else:st='Other'
     if not st:
      if len(base)==1:
       st=next(iter(base))
       if (st=='Leak/Burst' and nonwater_pipe) or (st=='Fire' and h('fire_context_extra',d) and not combustion and (not source_fire or re.search(r'\b(?:fire hazard|fire risk|rusted out)\b',d))):st='Other'
      elif base:
       if activity:st=activity
       elif paid and not h('separate',d):st=paid
       else:st='Other'
      else:st='Other'
     if wild_context and st in {'Fire','Other','Other Property Damage'} and (source_fire or wild_effect or postfire) and not (independent_app or independent_theft or independent_water or independent_wind):st='Wildfire'
     # E5 final causal evidence, prior to coverage, interest and form gates.
     probable=''
     local_origin=bool(LOCAL_FIRE.search(d)); real_fire=bool(REAL_FIRE.search(d)) or (local_origin and source_fire)
     if real_fire and not wild_context and not taking and not h('historical_fire',d) and (source_fire or 'Fire' in base):
      if (st in {'Breakdown','Other','Water NW','Leak/Burst','Backup','Other Property Damage'} and not h('separate',d)) or (st=='Other' and EXTINGUISH.search(d)):
       st='Fire'
     if source_fire and not wild_context and bool(EXTINGUISH.search(d)) and combustion and not taking:
      st='Fire'
     if source_fire and not wild_context and not taking and paid=='Fire' and st=='Other' and 'Fire' in candidates and bool(base&mw) and not h('separate',d):
      st='Fire'
     if LIGHTNING_FIRE.search(d) and not event_fire:
      st='Non-Water Storm'
     if weather_tree and pipe_fail and wind and re.search(r'\b(?:tree|branch|limb)\b.{0,180}\b(?:broke|break\w*|burst|damag\w*)\b.{0,20}\b(?:pipe|water line|plumbing)\b',d) and not taking:
      st='Non-Water Storm'
     if app and (qual_leak or pipe_fail or leak or app_ambiguous and water) and not strict_app and (st=='Breakdown' or st=='Other' and base=={'Leak/Burst'}) and 'Leak/Burst' in base and not (freeze_water or taking or combustion or wild_context):
      st='Leak/Burst'
     if re.search(r'\btoilet (?:tank )?(?:float|valve)\b.{0,55}\b(?:broke|fail\w*|leak\w*)\b',d) and water and not freeze_water:
      st='Leak/Burst'
     # E5 final approved freeze boundary: documented atmospheric freeze damage to equipment.
     exposed_water_equipment=bool(re.search(r'\b(?:solar (?:hot water |water |heating |heat )?(?:panels?|systems?|units?|collectors?|heaters?)|solar water heater panels?|solar panals?|pool heater|solar hot water system|heat exchanger on pool heater)\b',d))
     weather_freeze=bool(re.search(r'\b(?:freezing (?:weather|temperatures?|temps?)|cold weather|winter freeze|due to the weather|extreme cold|freeze in the month of (?:december|january|february))\b',d))
     freeze_damage=bool(re.search(r'\b(?:freeze damage|freezing damage|damag\w* (?:by|from|due to|because of) (?:the )?(?:freeze|freezing|frozen|cold)|(?:broke\w*|broken|cracked|split|ruptur\w*) (?:by|from|due to|because of) (?:the )?(?:freeze|freezing|frozen|cold)|(?:froze|frozen|freezing)\b.{0,65}\b(?:damag\w*|crack\w*|split|broke\w*|burst|ruptur\w*|leak\w*|not working|needs? to be replaced|require replacement)|(?:damag\w*|crack\w*|split|broke\w*|burst|ruptur\w*|fail\w*|leak\w*)\b.{0,40}\b(?:freeze damage|freezing|frozen water|frozen hvac)|water froze in\b.{0,60}\b(?:breaking|cracking|damag\w*))',d))
     equipment_freeze=(freeze and (app or exposed_water_equipment or bool(re.search(r'\b(?:heater|heat exchanger|heat pump|hvac|equipment|solar unit)\b',d))) and (weather_freeze or exposed_water_equipment) and (freeze_damage or (weather_freeze and freeze and bool(re.search(r'\b(?:froze|frozen|failed|damag\w*|crack\w*|split)\b',d)))) and not bool(re.search(r'\bfroze up\b',d)))
     if equipment_freeze and not (combustion or taking or wild_context or h('separate',d)):
      st='Water Weather'
     if (h('tenant',d) and h('grow',d) and re.search(r'\b(?:graffiti|holes drilled|vandal\w*|tin foil\w*)\b',d)) or re.search(r'\bsuspect\b.{0,40}\b(?:broke|smashed|destroyed)\b.{0,35}\b(?:doors?|windows?)\b',d):
      st='Theft/Vandalism'
     if st=='Other' and not (source_storm or source_water or source_fire or source_theft) and re.search(r'\b(?:roof (?:is )?separat\w* from (?:the )?house|(?:kitchen|floor|foundation|area of (?:the )?home)\b.{0,40}\b(?:is )?sinking|(?:drunk driver|vehicle|cv)\b.{0,35}\b(?:ran into|drove through|crashed into)\b.{0,30}\b(?:the )?(?:property|residence|home|house))\b',d):
      st='Other Property Damage'
     if re.search(r'\btenant\b.{0,25}\b(?:passed away|died)\b',d) and not re.search(r'\b(?:property damage|damaged|damage to|contamination|clean\w*up|bodily injury)\b',d):
      st='Other'
     independent_wind_e5=independent_wind and not re.search(r'\b(?:fire and wind|fire, heat|smoke|ash|embers?|fire damage|heat damage)\b',d)
     if event_fire and (h('evac',d) and app and (water or h('food',d)) or re.search(r'\b(?:fire and wind|fire, heat|water damage from broken pipes as a result of the fires)\b',d)) and not taking and not independent_wind_e5 and not re.search(r'\b(?:unrelated|independent|separate)\b.{0,30}\b(?:leak|failure|loss)\b',d):
      st='Wildfire'
     if not event_fire and row.catastrophe!='Yes' and not taking and (source_fire or st in {'Fire','Wildfire'} or named_event or WILD_EXPLICIT.search(d)):
      vegetation=bool(VEG_ORIGIN.search(d)); wild_evidence=bool(WILD_EXPLICIT.search(d)) or named_event or (h('wild',d) and not local_origin and not vegetation) or (vegetation and bool(re.search(r'\b(?:burned|burnt|consumed)\s+(?:approximately |about )?\d{1,3}(?:,\d{3})+ acres\b',d)))
      if wild_evidence and not local_origin and not (independent_wind_e5 or (independent_app and not h('evac',d) and not linked_fire_power)):
       st='Wildfire'
      elif vegetation and local_origin and not wild_evidence:
       st='Fire'
      elif vegetation and not local_origin and not wild_evidence:
       st='Other';probable='Wildfire'
      elif not local_origin and not wild_evidence and st in {'Fire','Wildfire','Other','Breakdown'} and (re.search(r'\bash(?:es)?\b',d) or h('evac',d)) and not real_fire and not re.search(r'\b(?:cigarette|cooking|burnt food|oven|fireplace|wood stove|furnace|smoke detector)\b',d):
       st='Other';probable='Wildfire' if re.search(r'\bash(?:es)?\b',d) else ''
     special_final=next((v for v in special if v in orig),'')
     # December 11 approval: explicit storm-initiated damage or unsupported
     # combustion in residual first-party storm CAT Fire cases. Keep precedence.
     if st=='Fire' and row.catastrophe=='Yes' and weather_event and source_storm and not (source_fire or wild_context or taking or liability or special_final) and first and not third:
      st=_refine_storm_cat_fire(d,storm_water,combustion,real_fire)
     if st=='Other' and (special_final or liability) and not candidates:
      sr=set()
      if source_fire:sr.add('Wildfire' if event_fire else 'Fire')
      if source_theft:sr.add('Theft/Vandalism')
      if source_storm and storm_impact:sr.add('Non-Water Storm')
      if source_storm and storm_water:sr.add('Water Weather')
      if len(sr)==1:st=next(iter(sr))
     # Mixed interest exception uses actual signed indemnity activity and explicit first-party context, not a row majority.
     if liability and first and third and st not in {'Other','Other Property Damage'} and not h('injury',d):
      fp=s['interest']['1st Party Property'];tp=s['interest']['3rd Party Casualty']
      if fp and not tp and not h('neighbor',d) and not bool(cause&{'Bodily Injury','Habitability','Personal Injury','Medical Payments','WC -Indemnity','WC-Med'}):liability=False
     if liability and re.search(r'\b(?:balcony|deck|stairs)\b.{0,60}\b(?:collapsed|fell)\b.{0,80}\b(?:injur\w*|people|persons|tenants)\b',d) and h('body_injury',d):st='Other';probable=''
     if st=='Other Property Damage' and (special_final or liability) and (not h('physical_property_damage',d) and not h('property_damage_strict',d) and not (vehicle and not h('body_injury',d)) or (h('body_injury',d) or bool(cause&{'Bodily Injury','Medical Payments','WC -Indemnity','WC-Med'})) and not h('property_damage_strict',d)):
      st='Other'
     if special_final:
      final=special_final;annotation=('Liability' if liability else st if st!='Other' else '') if final!='EQ' else ''
      if cause=={'Cal Add'}:annotation=''
     elif liability:final='Liability';annotation=st if st!='Other' else probable if probable=='Wildfire' else ''
     else:
      final=st;annotation=probable if st=='Other' else ''
      block={'Form 4':{'Fire','Wildfire','Non-Water Storm','Water Weather','Breakdown','Backup','Water NW'},'Form 6':storm}
      if row.business_line=='HOC' and st in block.get(row.policy_form,set()):final='Other';annotation=st
     out.append((cid,final,annotation))
    return pd.DataFrame(out, columns=['claim_id', 'iso_peril', 'modeling_peril']).set_index('claim_id')


_REPLAY_FIELDS = [
    'claim_desc', 'cause_of_loss', 'cause_group', 'coverage', 'coverage_type',
    'backup', 'breakdown', 'fire_flag', 'water_flag', 'structure_flag',
    'breakdown_flag', 'theft_flag', 'theftvand_flag', 'storm_flag',
    'liability_flag', 'pure_liability_flag',
]
_META_FIELDS = ['claim_desc', 'a_year', 'catastrophe', 'policy_form',
                'catastrophe_description']


def classify_claims(df):
    """Classify complete Oracle financial rows without changing their grain.

    Input: columns from load_peril_loss_unit (lowercase, current minimal SQL).
    The input iso_peril must be the SQL output after the HOC R10 correction.
    Output: original columns/order/index, with iso_peril replaced by the
    authoritative claim label, plus iso_peril_original and modeling_peril.
    Blank secondary annotations become null. No rows/financial values removed.
    """
    required = set(_REPLAY_FIELDS + _META_FIELDS + [
        'business_line', 'claim_nbr', 'iso_peril', 'loss_cause_cc_only',
        'loss_paid', 'loss_incurred', 'dcce_incurred', 'alae_incurred',
    ])
    missing = required.difference(df.columns)
    if missing:
        raise KeyError(f'Missing classifier inputs: {sorted(missing)}')
    if 'iso_peril_original' in df.columns or 'modeling_peril' in df.columns:
        raise ValueError('Expected unclassified Oracle financial rows.')
    # Work on separate row evidence. Preserve the caller's values and index.
    x = df[list(sorted(required))].reset_index(drop=True).copy()
    x['business_line'] = x['business_line'].map({'Homeowner': 'HOC', 'Dwelling Fire': 'DFC'})
    x['claim_nbr'] = x['claim_nbr'].astype('string').str.strip()
    if x['business_line'].isna().any() or x['claim_nbr'].isna().any() or x['claim_nbr'].eq('').any():
        raise ValueError('Missing or unrecognized business line/claim number.')
    x['claim_id'] = x.groupby(['business_line', 'claim_nbr'], sort=False).ngroup()
    if x[_META_FIELDS].groupby(x['claim_id']).nunique(dropna=False).gt(1).any().any():
        raise ValueError('Conflicting claim-level classifier metadata; inspect before classifying.')
    numeric = ['loss_paid', 'loss_incurred', 'dcce_incurred', 'alae_incurred']
    if x[numeric].isna().any().any():
        raise ValueError('Missing financial evidence; cannot treat NULL as zero.')
    if not x['catastrophe'].isin(['Yes', 'No']).all():
        raise ValueError('Expected Oracle catastrophe flags Yes/No.')
    sql_labels = set(M) | set(special) | {'Other'}
    if not x['iso_peril'].isin(sql_labels).all():
        raise ValueError('Unrecognized source ISO label.')
    # R10/form replay uses zero vs nonzero grouped components, exactly as E5.
    # ALAE = allocated + unallocated. Equality tests avoid needless subtraction.
    x['loss_nz'] = x['loss_incurred'].ne(0).astype(int)
    x['alloc_nz'] = x['dcce_incurred'].ne(0).astype(int)
    x['unalloc_nz'] = x['alae_incurred'].ne(x['dcce_incurred']).astype(int)
    x['form_n'] = pd.to_numeric(x['policy_form'].str.replace('Form ', '', regex=False), errors='coerce')
    # Oracle NULL/empty text must remain NULL during literal CASE evaluation.
    for col in ['claim_desc', 'cause_of_loss', 'cause_group', 'coverage', 'coverage_type']:
        x[col] = x[col].replace('', None)
    ho = x['business_line'].eq('HOC')
    x['underlying'] = x['iso_peril'].copy()
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore', message='This pattern is interpreted as a regular expression')
        replay = replay_hoc(x.loc[ho])
    x.loc[ho, 'iso_peril'] = replay['original']
    x.loc[ho, 'underlying'] = replay['underlying']
    for col in ['claim_desc', 'catastrophe_description', 'loss_cause_cc_only',
                'cause_of_loss', 'cause_group', 'policy_form']:
        x[col] = x[col].fillna('')
    labels = _classify_evidence(x)
    out = df.copy()
    out['iso_peril_original'] = x['iso_peril'].to_numpy()
    out['iso_peril'] = x['claim_id'].map(labels['iso_peril']).to_numpy()
    out['modeling_peril'] = x['claim_id'].map(labels['modeling_peril']).replace('', None).to_numpy()
    return out
