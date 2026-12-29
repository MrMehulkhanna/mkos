#!/usr/bin/env python3
"""Makes src/core/foods.json from what the USDA food database says.   python3 tools/food-table.py answers.json

answers.json: {id: {"id", "n": name, "p": protein, "f": fibre, "k": kcal, "m": [[measure, grams]…]}}, per 100 g, from the
search of FoodData Central (https://fdc.nal.usda.gov, data type “Survey (FNDDS)”). Its data are in the public domain (CC0).
Here is only which of its foods is meant by a word, and what one of it is.
"""
import json, pathlib, re, sys

# our name: (USDA name, unit, the measure that is “one”, other words)
FOODS = {
    "roti": ("Bread, chappatti or roti", "piece", "1 (?:medium|regular|small|large)", "chapati chapatti chappati rotli phulka"),
    "naan": ("Bread, naan", "piece", "1 piece", "nan"), "paratha": ("Bread, paratha", "piece", "1 paratha", "parantha prantha parotta"), "puri": ("Bread, puri", "piece", "1 puri", "poori"),
    "dal": ("Dal", "bowl", "1 cup", "daal|dhal|dal tadka|dal fry|dal makhani|lentil soup"), "lentil curry": ("Lentil curry", "bowl", "1 cup", "sambar|sambhar"),
    "rajma": ("Kidney beans, from dried, no added fat", "bowl", "1 cup", "kidney beans"), "chole": ("Chickpeas, from dried, no added fat", "bowl", "1 cup", "chana|channa|chickpeas|chhole|chana masala"),
    "moong": ("Mung beans, cooked", "bowl", "1 cup", "mung beans|moong dal|sprouts"), "rice": ("Rice, white, cooked, no added fat", "bowl", "1 cup", "chawal|white rice|steamed rice"),
    "brown rice": ("Rice, brown, cooked, no added fat", "bowl", "1 cup", ""), "dal rice": ("Lentil curry with rice", "bowl", "1 cup", "dal chawal|dal and rice|khichdi|khichri"),
    "rajma rice": ("Kidney beans and white rice", "bowl", "1 cup", "rajma chawal"), "chicken biryani": ("Biryani with chicken", "bowl", "1 cup", ""), "mutton biryani": ("Biryani with meat", "bowl", "1 cup", ""),
    "biryani": ("Biryani with vegetables", "bowl", "1 cup", "veg biryani|pulao|veg pulao"), "dosa": ("Dosa, plain", "piece", "1 medium", "plain dosa"), "masala dosa": ("Dosa, with filling", "piece", "1 small", ""),
    "idli": ("Idli", "piece", "1 item", "idly"), "vada": ("Vada", "piece", "1 (?:item|vada)", "medu vada|wada"), "upma": ("Upma", "bowl", "1 cup", ""), "samosa": ("Samosa", "piece", "1 (?:samosa|medium|regular)", ""), "pakora": ("Pakora", "piece", "1 pakora", "pakoda|bhajiya"),
    "paneer": ("Cheese, paneer", "cup", "1 cup", ""), "palak paneer": ("Palak Paneer", "bowl", "1 cup", ""), "saag": ("Channa Saag", "bowl", "1 cup", "chana saag|sarson ka saag"),
    "chicken curry": ("Chicken curry", "bowl", "1 cup", "butter chicken|chicken masala"), "chicken": ("Chicken breast, baked, broiled, or roasted, skin not eaten, from raw|Chicken breast, baked, coated, skin / coating not eaten|Chicken breast, NS as to cooking method, skin not eaten", "piece", "1 (?:medium|small|breast)", "chicken breast|grilled chicken|tandoori chicken|chicken tikka"),
    "meat curry": ("Beef curry", "bowl", "1 cup", "mutton curry|mutton|lamb curry|goat curry|beef curry"), "fish curry": ("Fish curry", "bowl", "1 cup", ""), "fish": ("Fish, NS as to type, baked or broiled, no added fat|Fish, salmon, baked or broiled, no added fat|Salmon, baked or broiled, no added fat", "piece", "1 (?:small|medium|fillet)", "salmon"),
    "tuna": ("Fish, tuna, canned|Tuna, canned, NS as to oil or water pack|Tuna, canned, water pack", "can", "1 (?:can|cup)", ""),
    "egg": ("Egg, whole, boiled or poached", "piece", "1 egg", "boiled egg|anda|ande"), "omelette": ("Egg omelet or scrambled egg, NS as to fat", "egg", "1 egg", "omelet|scrambled egg|fried egg|egg bhurji|bhurji"), "egg white": ("Egg white omelet, scrambled, or fried, no added fat", "piece", "1 egg white", ""),
    "milk": ("Milk, whole", "glass", "1 cup", "doodh"), "low fat milk": ("Milk, reduced fat (2%)", "glass", "1 cup", "toned milk"), "curd": ("Yogurt, whole milk, plain|Yogurt, NS as to type of milk, plain", "bowl", "1 cup", "dahi|yogurt|yoghurt"), "greek yogurt": ("Yogurt, Greek, whole milk, plain|Yogurt, Greek, NS as to type of milk, plain", "bowl", "1 cup", "greek yoghurt"),
    "lassi": ("Lassi|Yogurt drink|Milk, lassi", "glass", "1 cup", ""), "buttermilk": ("Buttermilk, fat free (skim)|Buttermilk, low fat (1%)|Milk, buttermilk", "glass", "1 cup", "chaas|chhach"), "raita": ("Yogurt with vegetables|Raita", "bowl", "1 cup", ""),
    "banana": ("Banana, raw", "piece", "1 (?:banana|medium|regular)", "kela"), "apple": ("Apple, raw", "piece", "1 (?:medium|regular)", "seb"), "orange": ("Orange, raw", "piece", "1 (?:medium|regular|orange)", "santra|kinnow"), "mango": ("Mango, raw", "piece", "1 (?:mango|medium|regular)", "aam"),
    "guava": ("Guava, raw", "piece", "1 (?:guava|medium|regular)", "amrood"), "papaya": ("Papaya, raw", "cup", "1 cup", "papita"), "grapes": ("Grapes, raw", "cup", "1 cup", "angoor|grape"), "watermelon": ("Watermelon, raw", "cup", "1 cup", "tarbuj"), "pomegranate": ("Pomegranate, raw", "piece", "1 pomegranate", "anar"),
    "almonds": ("Almonds, unsalted|Almonds, NFS|Almonds, unroasted", "almond", "1 (?:almond|nut)", "almond|badam"), "peanuts": ("Peanuts, unsalted|Peanuts, NFS|Peanuts, dry roasted, unsalted", "cup", "1 cup", "peanut|mungfali|groundnuts"), "cashews": ("Cashews, unsalted|Cashews, NFS", "cashew", "1 (?:cashew|nut)", "cashew|kaju"), "walnuts": ("Walnuts", "walnut", "1 (?:walnut|nut|half)", "walnut|akhrot"),
    "peanut butter": ("Peanut butter", "tablespoon", "1 tablespoon", ""), "bread": ("Bread, white", "slice", "1 (?:regular|medium|slice)", "white bread|toast|bread slice"), "brown bread": ("Bread, whole wheat", "slice", "1 (?:regular|medium|slice)", "whole wheat bread|wheat bread|atta bread"),
    "oats": ("Oatmeal, regular or quick, made with water, no added fat|Oatmeal, NS as to regular, quick, or instant, NS as to fat|Oatmeal, regular or quick, made with milk, no added fat", "bowl", "1 cup", "oatmeal|porridge|daliya|dalia"), "corn flakes": ("Cereal, corn flakes, plain", "bowl", "1 cup", "cornflakes|cereal"), "muesli": ("Cereal, muesli", "bowl", "1 cup", "granola"),
    "potato curry": ("Potato curry|Potato, curry|Vegetable curry", "bowl", "1 cup", "aloo sabzi|aloo|aloo curry|sabzi|sabji|mixed vegetables|mix veg"), "cauliflower": ("Cauliflower, cooked, no added fat|Cauliflower, fresh, cooked, no added fat|Cauliflower, NS as to form, cooked", "bowl", "1 cup", "gobi|aloo gobi"), "okra": ("Okra, cooked, no added fat|Okra, fresh, cooked, no added fat|Okra, NS as to form, cooked", "bowl", "1 cup", "bhindi"),
    "salad": ("Lettuce, salad with assorted vegetables including tomatoes and/or carrots, no dressing|Mixed salad greens, raw", "bowl", "1 cup", "green salad"), "cucumber": ("Cucumber, raw", "cup", "1 cup", "kheera"), "carrot": ("Carrots, raw", "piece", "1 (?:medium|regular|carrot)", "gajar"), "tomato": ("Tomatoes, raw", "piece", "1 (?:medium|regular|tomato)", ""), "spinach": ("Spinach, cooked, no added fat|Spinach, fresh, cooked, no added fat|Spinach, NS as to form, cooked", "bowl", "1 cup", "palak"), "broccoli": ("Broccoli, cooked, no added fat|Broccoli, fresh, cooked, no added fat|Broccoli, NS as to form, cooked", "bowl", "1 cup", ""),
    "tofu": ("Soybean curd|Tofu|Soybean curd, fresh", "cup", "1 cup", ""), "whey protein": ("Protein powder, whey based|Nutritional powder mix, protein, NFS|Nutritional powder mix, whey based, NFS", "scoop", "1 scoop", "protein powder|whey"),
    "coffee": ("Coffee, brewed", "cup", "1 cup", "black coffee"), "milk coffee": ("Coffee, Latte|Coffee, cafe con leche", "cup", "1 cup", "latte|cappuccino|cold coffee"), "tea": ("Tea, hot, leaf, black", "cup", "1 cup", "black tea|green tea"), "chai": ("Tea, hot, chai, with milk|Tea, chai, with milk", "cup", "1 cup", "milk tea|masala chai"),
    "noodles": ("Noodles, cooked", "bowl", "1 cup", "maggi|chowmein"), "pasta": ("Pasta, cooked", "bowl", "1 cup", ""), "hummus": ("Hummus, plain", "tablespoon", "1 tablespoon", ""), "edamame": ("Edamame, cooked", "bowl", "1 cup", ""), "popcorn": ("Popcorn, ready-to-eat, plain", "bowl", "1 cup", ""), "chips": ("Potato chips, plain", "cup", "1 cup", "crisps"), "green beans": ("Green beans, fresh, cooked, no added fat", "bowl", "1 cup", ""),
}
# The USDA numbers as Wikipedia's food tables and public copies of the database give them (protein, fibre, kcal per 100 g; one, cup in
# grams; unit; other words). Weights of one piece are the usual household measures. Used where the search above gave no answer.
MORE = {
    "banana": (1.09, 2.6, 89, 118, 150, "piece", "kela"), "apple": (0.26, 2.4, 52, 182, 125, "piece", "seb"), "orange": (0.94, 2.4, 47, 131, 180, "piece", "santra|kinnow"), "mango": (0.82, 1.6, 60, 200, 165, "piece", "aam"),
    "guava": (2.55, 5.4, 68, 55, 165, "piece", "amrood"), "papaya": (0.47, 1.7, 43, 145, 145, "cup", "papita"), "grapes": (0.72, 0.9, 69, 151, 151, "cup", "angoor|grape"), "watermelon": (0.61, 0.4, 30, 152, 152, "cup", "tarbuj"),
    "pomegranate": (1.67, 4, 83, 282, 174, "piece", "anar"), "pineapple": (0.54, 1.4, 50, 165, 165, "cup", "ananas"), "pear": (0.36, 3.1, 57, 178, 140, "piece", "nashpati"), "kiwi": (1.14, 3, 61, 69, 180, "piece", ""), "strawberry": (0.67, 2, 32, 12, 152, "piece", "strawberries"),
    "avocado": (2, 6.7, 160, 150, 150, "piece", ""), "dates": (2.4, 8, 282, 7, 147, "date", "date fruit|khajoor|khajur"), "raisins": (3.3, 4.5, 299, 9, 145, "tablespoon", "kishmish"),
    "almonds": (21.2, 12.5, 579, 1.2, 143, "almond", "almond|badam"), "peanuts": (25, 9, 570, 28, 146, "handful", "peanut|mungfali|groundnuts"), "cashews": (18.22, 3.3, 553, 1.6, 137, "cashew", "cashew|kaju"), "walnuts": (15.23, 6.7, 654, 4, 100, "walnut", "walnut|akhrot"),
    "peanut butter": (22.5, 4.8, 597, 16, 258, "tablespoon", ""), "bread": (9.4, 2.3, 270, 27, None, "slice", "white bread|toast|bread slice"), "brown bread": (12.3, 6, 254, 32, None, "slice", "whole wheat bread|wheat bread|atta bread"),
    "oats": (2.5, 1.7, 71, 234, 234, "bowl", "oatmeal|porridge|daliya|dalia"), "potato": (1.9, 1.8, 87, 136, 156, "piece", "boiled potato"), "sweet potato": (2, 3.3, 90, 114, 200, "piece", "shakarkandi"),
    "cauliflower": (1.9, 2, 25, 107, 107, "bowl", "gobi"), "okra": (1.9, 3.3, 33, 100, 100, "bowl", "bhindi"), "spinach": (2.9, 2.2, 23, 30, 30, "cup", "palak"), "broccoli": (2.82, 2.6, 34, 91, 91, "bowl", ""), "cabbage": (1.28, 2.5, 25, 89, 89, "bowl", "patta gobi"), "peas": (5.42, 5.1, 81, 145, 145, "bowl", "matar|green peas"),
    "salad": (0.9, 1.2, 14, 72, 72, "bowl", "lettuce|green salad"), "cucumber": (0.65, 0.5, 15, 104, 104, "cup", "kheera"), "carrot": (0.93, 2.8, 41, 61, 128, "piece", "gajar"), "tomato": (0.9, 1.2, 18, 123, 180, "piece", ""), "onion": (1.1, 1.7, 40, 110, 160, "piece", "pyaz"),
    "chicken": (31, 0, 165, 86, 140, "piece", "chicken breast|grilled chicken|tandoori chicken|chicken tikka"), "fish": (22.1, 0, 206, 85, 135, "piece", "salmon|grilled fish"), "tuna": (25.5, 0, 116, 165, 154, "can", ""), "tofu": (8.1, 0.3, 76, 85, 248, "piece", ""),
    "pizza": (10.4, 2.2, 268, 107, None, "slice", "cheese pizza"), "burger": (16.5, 1.7, 297, 150, None, "piece", "hamburger"), "cheeseburger": (16.5, 2, 308, 150, None, "piece", "cheese burger"),
    "fries": (3.4, 3.8, 312, 117, None, "portion", "french fries|finger chips"), "nuggets": (15.9, 0.9, 307, 16, None, "piece", "chicken nuggets"), "fried chicken": (21.1, 0.5, 267, 75, None, "piece", "kfc"), "nachos": (4.3, 3.2, 343, 80, None, "portion", ""),
    "onion rings": (3.9, 2.7, 411, 80, None, "portion", ""), "hot dog": (11.7, 0, 322, 48, None, "sausage", "sausage"), "sandwich": (10.5, 1.2, 213, 150, None, "piece", "sub"), "chicken sandwich": (10.9, 1.4, 276, 152, None, "piece", "chicken burger"),
    "ice cream": (3.5, 0.7, 207, 66, 132, "scoop", "icecream|kulfi"), "chocolate": (3.9, 5.5, 507, 40, None, "bar", "milk chocolate|dairy milk"), "kitkat": (6.5, 1, 518, 42, None, "bar", "kit kat"), "cookies": (4.9, 1.7, 492, 15, None, "piece", "cookie|biscuit"), "cake": (5, 0.6, 353, 80, None, "piece", "pastry|cup cake|cupcake"),
    "cola": (0, 0, 41, 330, 250, "can", "coke|pepsi|coca cola|soft drink|cold drink|soda|sprite|fanta|thums up"), "orange juice": (0.81, 0.2, 45, 248, 248, "glass", "juice|fruit juice"),
    "butter": (0.85, 0, 717, 14, 227, "tablespoon", "makhan"), "cheese": (23.3, 0, 408, 20, 113, "slice", "cheddar"), "honey": (0.3, 0.2, 304, 21, 339, "tablespoon", "shahad"), "jam": (0.37, 1.1, 278, 20, None, "tablespoon", ""), "mayonnaise": (0.96, 0, 680, 14, 220, "tablespoon", "mayo"), "ketchup": (1, 0.3, 101, 17, 240, "tablespoon", "tomato sauce"),
    "sugar": (0, 0, 387, 4, 200, "teaspoon", "cheeni"), "whey protein": (78.1, 3.1, 352, 30, None, "scoop", "protein powder|whey"), "granola": (13.7, 8.9, 489, 50, 122, "bowl", "muesli"), "granola bar": (10.1, 5.3, 471, 25, None, "bar", "cereal bar"), "corn": (3.4, 2.4, 96, 100, 164, "cob", "sweet corn|bhutta"),
    "buttermilk": (3.2, 0, 62, 245, 245, "glass", "chaas|chhach"), "ghee": (0.28, 0, 876, 14, None, "tablespoon", ""), "coffee": (0.1, 0, 1, 240, 240, "cup", "black coffee"), "tea": (0, 0, 1, 240, 240, "cup", "black tea|green tea"),
}
# made of the foods above: parts by weight, the rest is water
MIXED = {"chai": ({"milk": .5}, 200, "cup", "milk tea|masala chai"), "milk coffee": ({"milk": .6}, 240, "cup", "latte|cappuccino|cold coffee"), "lassi": ({"curd": .7}, 240, "glass", ""), "raita": ({"curd": .8, "cucumber": .2}, 200, "bowl", "")}

JUNK = set("samosa pakora puri chips pizza burger cheeseburger fries nuggets nachos cola chocolate kitkat cookies cake noodles".split()) | {"fried chicken", "onion rings", "hot dog", "ice cream"}     # the user can say otherwise
KATORI = 150      # a bowl of dal or curry at home; a cup of the USDA (240 g) would count too much

answers = json.loads(pathlib.Path(sys.argv[1]).read_text())
by = {f["n"].lower(): f for f in answers.values()}
out, lack = [], []
for name, (usda, unit, one, aka) in FOODS.items():
    f = next((by[u.lower()] for u in usda.split("|") if u.lower() in by), None)
    if not f or None in (f["p"], f["f"], f["k"]): lack.append(name); continue
    grams = lambda pat: next((g for m, g in f["m"] if re.match(pat, m, re.I)), None)
    cup, single = grams(r"1 cup(?:, (?:cooked|raw|sliced|diced|whole|NFS|chopped|slices))?$") or grams("1 cup"), grams(one + r"\b")
    if not (cup or single): lack.append(name + " (no measure)"); continue
    words = [w for w in (aka.split("|") if "|" in aka else [aka] if name in ("dosa", "whey protein") or " " in aka and unit != "piece" else aka.split()) if w]
    out.append({"name": name, "aka": words, "protein": f["p"], "fibre": f["f"], "kcal": f["k"], "one": KATORI if unit == "bowl" and cup and cup > 180 else single or cup, "cup": cup, "unit": unit, "fdc": f["id"]})
got = {f["name"]: f for f in out}
for name, (p, f, k, one, cup, unit, aka) in MORE.items():
    if name not in got: got[name] = {"name": name, "aka": [w for w in aka.split("|") if w], "protein": p, "fibre": f, "kcal": k, "one": one, "cup": cup, "unit": unit}
for name, (parts, one, unit, aka) in MIXED.items():
    if name not in got: got[name] = {"name": name, "aka": [w for w in aka.split("|") if w], **{n: round(sum(got[x][n] * w for x, w in parts.items()), 2) for n in ("protein", "fibre", "kcal")}, "one": one, "cup": one, "unit": unit}
for n in JUNK: got[n]["junk"] = True
for n in ("burger", "cheeseburger", "sandwich"): got[n]["not"] = "veg veggie vegetable aloo tikki paneer cheese egg mushroom soya fish peanut jam grilled".split()     # the table means the ones with meat
got["cheeseburger"]["not"].remove("cheese")
out, lack = list(got.values()), [n for n in FOODS if n not in got]
dest = pathlib.Path(__file__).resolve().parent.parent / "src/core/foods.json"
dest.write_text(json.dumps({"source": "USDA FoodData Central (public domain, CC0): entries with an “fdc” number are read from it, the others are its numbers as quoted elsewhere, see tools/food-table.py. Per 100 g; “one” and “cup” in grams.", "foods": out}, ensure_ascii=False, indent=0) + "\n")
print(len(out), "foods;", "missing:", ", ".join(lack) or "none")
