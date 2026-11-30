import random
from time import localtime
from requests import get, post
from datetime import datetime, date
from zhdate import ZhDate
import sys
import os


# ===== 以下两个语料池为新增内容，不影响原有逻辑 =====
# 早安问候语池：配合模板里的 {{greeting.DATA}}，每人每天随机取一条
GREETINGS = [
    "新的一天也要元气满满哦",
    "记得吃早餐呀",
    "今天的你也很棒",
    "愿你今天万事顺遂",
    "把烦恼丢给昨天，把期待留给今天",
    "太阳都出来了，你也支棱起来吧",
    "又是离梦想更近一步的一天",
    "今天也要笑着面对生活",
    "愿你被这个世界温柔以待",
    "拉开窗帘，让阳光进来",
]

# 鼓励语池：词霸金句取不到时的兜底，也可作为 {{note_ch.DATA}} 的备选
ENCOURAGEMENTS = [
    "你比你想象中更有力量",
    "别怕慢，就怕站，往前挪一步也算数",
    "今天的努力，是明天的底气",
    "日子是过出来的，不是熬出来的",
    "你走的每一步都算数",
    "星光不问赶路人，时光不负有心人",
    "先处理心情，再处理事情",
    "慢慢来，比较快",
    "与其担心未来，不如好好把握现在",
    "每天进步一点点，一年后的你会感谢现在的自己",
    "生活明朗，万物可爱",
    "所有的好运，都藏在你的善良和努力里",
    "别慌，月亮也正在大海某处迷茫",
    "把今天过好，就是对未来最好的交代",
    "你只管努力，剩下的交给时间",
    "风吹过来的时候，记得迎着它走",
    "今天也要对自己好一点",
    "把自己活成一束光，谁靠近你谁就取暖",
]
# ===== 新增内容结束 =====


def get_color():
    # 获取随机颜色
    get_colors = lambda n: list(map(lambda i: "#" + "%06x" % random.randint(0, 0xFFFFFF), range(n)))
    color_list = get_colors(100)
    return random.choice(color_list)


# ===== 固定配色（新增）：语义化颜色，替代随机色，让消息样式精致统一 =====
PALETTE = {
    "date": "#7367F0",       # 紫罗兰
    "region": "#00B8D4",     # 青
    "wind_dir": "#78909C",   # 灰蓝
    "wind_power": "#78909C",
    "humidity": "#26A69A",   # 青绿
    "dress": "#8D6E63",      # 暖棕
    "greeting": "#66BB6A",   # 草绿
    "love_day": "#FF5C8A",   # 恋爱粉
    "birthday": "#FF8AAB",   # 生日粉
    "note_en": "#95A5A6",    # 灰
    "note_ch": "#FFA726",    # 橙金
    "low_temp": "#42A5F5",   # 冷蓝
    "high_temp": "#FF7043",  # 暖橙红
}


def weather_color(text):
    """按天气现象配色：雨蓝、雪浅蓝、雷紫、雾灰、晴橙、其余蓝紫。"""
    text = str(text)
    if "雨" in text:
        return "#42A5F5"
    if "雪" in text:
        return "#90CAF9"
    if "雷" in text:
        return "#7E57C2"
    if "雾" in text or "霾" in text:
        return "#90A4AE"
    if "晴" in text:
        return "#FFA000"
    return "#5C6BC0"


def weather_emoji(text):
    """按天气现象挑 emoji，拼在天气文字后面。"""
    text = str(text)
    for keyword, emoji in [("雷", "⛈"), ("雪", "❄️"), ("雨", "🌧"),
                           ("雾", "🌫"), ("霾", "😷"), ("阴", "☁️"),
                           ("云", "⛅"), ("晴", "☀️")]:
        if keyword in text:
            return emoji
    return "🌤"


def temp_color(text):
    """按温度配色：>=30 炽红、<=5 冰蓝、其余暖橙。"""
    t = cnum(text)
    if t is None:
        return "#FF7043"
    if t >= 30:
        return "#E53935"
    if t <= 5:
        return "#1E88E5"
    return "#FB8C00"


def get_access_token():
    # appId
    app_id = config["app_id"]
    # appSecret
    app_secret = config["app_secret"]
    post_url = ("https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={}&secret={}"
                .format(app_id, app_secret))
    try:
        access_token = get(post_url).json()['access_token']
    except KeyError:
        print("获取access_token失败，请检查app_id和app_secret是否正确")
        os.system("pause")
        sys.exit(1)
    # print(access_token)
    return access_token


def get_weather(region):
    # 和风天气：实况（含湿度/风力），原逻辑不动，只多取两个字段
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                      'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/103.0.0.0 Safari/537.36'
    }
    key = config["weather_key"]
    region_url = "https://geoapi.qweather.com/v2/city/lookup?location={}&key={}".format(region, key)
    response = get(region_url, headers=headers).json()
    if response["code"] == "404":
        print("推送消息失败，请检查地区名是否有误！")
        os.system("pause")
        sys.exit(1)
    elif response["code"] == "401":
        print("推送消息失败，请检查和风天气key是否正确！")
        os.system("pause")
        sys.exit(1)
    else:
        # 获取地区的location--id
        location_id = response["location"][0]["id"]
    weather_url = "https://devapi.qweather.com/v7/weather/now?location={}&key={}".format(location_id, key)
    response = get(weather_url, headers=headers).json()
    now = response["now"]
    return {
        "weather": now["text"],
        "temp": now["temp"] + u"\N{DEGREE SIGN}" + "C",
        "wind_dir": now.get("windDir", "-"),
        "humidity": "{}%".format(now.get("humidity", "-")),
        "wind_power": "{}级".format(now.get("windScale", "-")),
        "location_id": location_id,
    }


def get_today_range(location_id):
    # 新增：和风天气 3 天预报接口取今日最高/最低温，失败不影响推送（返回空）
    try:
        key = config["weather_key"]
        url = "https://devapi.qweather.com/v7/weather/3d?location={}&key={}".format(location_id, key)
        r = get(url).json()
        cast = r["daily"][0]
        return (cast.get("tempMin", "") + u"\N{DEGREE SIGN}C",
                cast.get("tempMax", "") + u"\N{DEGREE SIGN}C")
    except Exception:
        return "", ""


def cnum(text):
    # 新增：从 "18°C" 里取数字，取不到返回 None
    try:
        return float(str(text).replace(u"\N{DEGREE SIGN}C", "").replace("°C", "").strip())
    except (TypeError, ValueError):
        return None


def dress_advice(low, high):
    # 新增：按今日最低/最高温给穿衣建议
    lo, hi = cnum(low), cnum(high)
    if hi is None and lo is None:
        return ""
    base = lo if lo is not None else hi
    top = hi if hi is not None else base
    if top >= 33:
        return "今天挺热，注意防晒防暑☀"
    if lo is not None and lo <= 0:
        return "零下了，羽绒服安排上❄"
    if lo is not None and lo <= 10:
        return "降温明显，厚外套穿上🧥"
    if top - base >= 12:
        return "昼夜温差大，早晚加件外套"
    if base <= 18:
        return "早晚偏凉，备件薄外套🧥"
    return "温度舒适，穿你喜欢的就好🌸"


def get_birthday(birthday, year, today):
    birthday_year = birthday.split("-")[0]
    # 判断是否为农历生日
    if birthday_year[0] == "r":
        r_mouth = int(birthday.split("-")[1])
        r_day = int(birthday.split("-")[2])
        # 获取农历生日的今年对应的月和日
        try:
            birthday = ZhDate(year, r_mouth, r_day).to_datetime().date()
        except TypeError:
            print("请检查生日的日子是否在今年存在")
            os.system("pause")
            sys.exit(1)
        birthday_month = birthday.month
        birthday_day = birthday.day
        # 今年生日
        year_date = date(year, birthday_month, birthday_day)

    else:
        # 获取国历生日的今年对应月和日
        birthday_month = int(birthday.split("-")[1])
        birthday_day = int(birthday.split("-")[2])
        # 今年生日
        year_date = date(year, birthday_month, birthday_day)
    # 计算生日年份，如果还没过，按当年减，如果过了需要+1
    if today > year_date:
        if birthday_year[0] == "r":
            # 获取农历明年生日的月和日
            r_last_birthday = ZhDate((year + 1), r_mouth, r_day).to_datetime().date()
            birth_date = date((year + 1), r_last_birthday.month, r_last_birthday.day)
        else:
            birth_date = date((year + 1), birthday_month, birthday_day)
        birth_day = str(birth_date.__sub__(today)).split(" ")[0]
    elif today == year_date:
        birth_day = 0
    else:
        birth_date = year_date
        birth_day = str(birth_date.__sub__(today)).split(" ")[0]
    return birth_day


def get_ciba():
    url = "http://open.iciba.com/dsapi/"
    headers = {
        'Content-Type': 'application/json',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                      'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/103.0.0.0 Safari/537.36'
    }
    r = get(url, headers=headers)
    note_en = r.json()["content"]
    note_ch = r.json()["note"]
    return note_ch, note_en


def send_message(to_user, access_token, region_name, weather, note_ch, note_en):
    url = "https://api.weixin.qq.com/cgi-bin/message/template/send?access_token={}".format(access_token)
    week_list = ["星期日", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六"]
    year = localtime().tm_year
    month = localtime().tm_mon
    day = localtime().tm_mday
    today = datetime.date(datetime(year=year, month=month, day=day))
    week = week_list[today.isoweekday() % 7]
    # 获取在一起的日子的日期格式
    love_year = int(config["love_date"].split("-")[0])
    love_month = int(config["love_date"].split("-")[1])
    love_day = int(config["love_date"].split("-")[2])
    love_date = date(love_year, love_month, love_day)
    # 获取在一起的日期差
    love_days = str(today.__sub__(love_date)).split(" ")[0]
    # 获取所有生日数据
    birthdays = {}
    for k, v in config.items():
        if k[0:5] == "birth":
            birthdays[k] = v
    # 新增：今日最高/最低温（取不到则为空串，模板里显示空白）
    low_temp, high_temp = get_today_range(weather.get("location_id", ""))
    data = {
        "touser": to_user,
        "template_id": config["template_id"],
        "url": "",  # 置空：点击消息不再跳转到已失效的演示链接（也就不会 404）
        "topcolor": "#FF0000",
        "data": {
            "date": {
                "value": "{} {}".format(today, week),
                "color": PALETTE["date"]
            },
            "region": {
                "value": "━━ {} ━━".format(region_name),
                "color": PALETTE["region"]
            },
            "weather": {
                "value": "{} · 气温 {}~{}".format(weather["weather"], low_temp or "-", high_temp or "-"),
                "color": weather_color(weather["weather"])
            },
            "temp": {
                "value": "现在 {}".format(weather["temp"]),
                "color": temp_color(weather["temp"])
            },
            "wind_dir": {
                "value": "{} {} · 湿度 {}".format(weather["wind_dir"], weather.get("wind_power", "-"), weather.get("humidity", "-")),
                "color": PALETTE["wind_dir"]
            },
            "love_day": {
                "value": "━━ 恋爱第 {} 天 ━━".format(love_days),
                "color": PALETTE["love_day"]
            },
            "note_en": {
                "value": note_en,
                "color": PALETTE["note_en"]
            },
            "note_ch": {
                "value": ("寄语：" + note_ch) if note_ch else (("寄语：" + note_en) if note_en else ""),
                "color": PALETTE["note_ch"]
            },
            # ===== 以下字段为新增，老模板不写这些占位符就自动忽略，完全不影响现有推送 =====
            "greeting": {
                "value": random.choice(GREETINGS),
                "color": PALETTE["greeting"]
            },
            "low_temp": {
                "value": low_temp or "-",
                "color": PALETTE["low_temp"]
            },
            "high_temp": {
                "value": high_temp or "-",
                "color": PALETTE["high_temp"]
            },
            "humidity": {
                "value": weather.get("humidity", "-"),
                "color": PALETTE["humidity"]
            },
            "wind_power": {
                "value": weather.get("wind_power", "-"),
                "color": PALETTE["wind_power"]
            },
            "dress": {
                "value": dress_advice(low_temp, high_temp) or "-",
                "color": PALETTE["dress"]
            }
            # ===== 新增字段结束 =====
        }
    }
    # ===== 整行字段（新增）：每行整句由代码带颜色发出，模板里一行只放一个占位符 =====
    # 纯文字分隔线，不用 emoji，避免部分手机显示不出来
    greet = random.choice(GREETINGS)
    note_line = note_ch if note_ch else note_en
    line_fields = {
        "line_greet": {"value": greet, "color": "#66BB6A"},                      # 草绿
        "line_date": {"value": "{} {}".format(today, week), "color": "#7367F0"},  # 紫
        "line_weather": {"value": "━━ {} · {} ━━".format(region_name, weather["weather"]), "color": weather_color(weather["weather"])},
        "line_temp": {"value": "气温 {} ~ {}｜现在 {}".format(low_temp or "-", high_temp or "-", weather["temp"]), "color": "#FB8C00"},
        "line_wind": {"value": "{} {}｜湿度 {}".format(weather["wind_dir"], weather.get("wind_power", "-"), weather.get("humidity", "-")), "color": "#78909C"},
        "line_dress": {"value": "穿衣：{}".format(dress_advice(low_temp, high_temp) or "按需穿搭"), "color": "#8D6E63"},
        "line_love": {"value": "━━ 恋爱第 {} 天 ━━".format(love_days), "color": "#FF5C8A"},  # 恋爱粉
        "line_note": {"value": "寄语：{}".format(note_line) if note_line else "", "color": "#FFA726"},  # 橙金
    }
    data["data"].update(line_fields)
    for key, value in birthdays.items():
        # 获取距离下次生日的时间
        birth_day = get_birthday(value["birthday"], year, today)
        if birth_day == 0:
            birthday_data = "今天{}生日哦，祝{}生日快乐！".format(value["name"], value["name"])
        else:
            birthday_data = "距离{}的生日还有{}天".format(value["name"], birth_day)
        # 将生日数据插入data（整行带分隔线+带色）
        data["data"][key] = {"value": "━━ {} ━━".format(birthday_data), "color": PALETTE["birthday"]}
    headers = {
        'Content-Type': 'application/json',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                      'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/103.0.0.0 Safari/537.36'
    }
    try:
        response = post(url, headers=headers, json=data).json()
    except Exception as e:
        print("推送请求异常，下一条继续：", e)
        return
    if response["errcode"] == 40037:
        print("推送消息失败，请检查模板id是否正确")
    elif response["errcode"] == 40036:
        print("推送消息失败，请检查模板id是否为空")
    elif response["errcode"] == 40003:
        print("推送消息失败，请检查微信号是否正确")
    elif response["errcode"] == 0:
        print("推送消息成功")
    else:
        print(response)


if __name__ == "__main__":
    try:
        with open("config.txt", encoding="utf-8") as f:
            config = eval(f.read())
    except FileNotFoundError:
        print("推送消息失败，请检查config.txt文件是否与程序位于同一路径")
        os.system("pause")
        sys.exit(1)
    except SyntaxError:
        print("推送消息失败，请检查配置文件格式是否正确")
        os.system("pause")
        sys.exit(1)

    # 获取accessToken
    accessToken = get_access_token()
    # 接收的用户
    users = config["user"]
    # 传入地区获取天气信息（改为返回字典，包含湿度/风力等新增字段）
    region = config["region"]
    weather = get_weather(region)
    note_ch = config["note_ch"]
    note_en = config["note_en"]
    if note_ch == "" and note_en == "":
        # 获取词霸每日金句，接口挂了就用本地鼓励语池兜底，不再导致整个程序崩掉
        try:
            note_ch, note_en = get_ciba()
        except Exception:
            note_ch = random.choice(ENCOURAGEMENTS)
            note_en = ""
    # 公众号推送消息
    for user in users:
        send_message(user, accessToken, region, weather, note_ch, note_en)
    os.system("pause")
