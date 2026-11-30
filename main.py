#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
daily_reminder 多人版 —— 微信测试号模板消息定时推送

在 2022 年爆火的 daily_reminder（limoest）基础上改造：
  1. 多人独立配置：每人自己的称呼 / 城市 / 恋爱纪念日 / 生日倒计时
  2. 每人随机不同的早安问候语 + 鼓励语
  3. 天气源：默认高德地图 API（免费、中国区县级城市精准、返回中文），
     可切换 Open-Meteo（weather_provider 设为 "open-meteo"，无需 Key，但区县名匹配不稳）
     或和风天气（"qweather"，需 key + API Host）
  4. 信息加料：农历日期、今日最高/最低温、湿度、风力等级、按温度的穿衣建议
  5. 去掉 os.system("pause") 和 eval()，兼容 GitHub Actions（Linux）环境
  6. 敏感信息（appId/appSecret/key）优先从环境变量读取，避免明文入库

模板数据字段（发给微信的数据，模板里写多少就显示多少，多余的自动忽略）：
  date week lunar region weather temp low_temp high_temp
  wind_dir wind_power humidity dress
  name greeting love_day birthday1 birthday2 note_en note_ch

用法：
  本地测试：把 config.example.json 复制为 config.json 填好，然后 python main.py
  GitHub Actions：Secrets 配置 WECHAT_APP_ID / WECHAT_APP_SECRET / AMAP_KEY
"""
import json
import os
import random
import sys
from datetime import date, datetime

import requests

try:
    from zhdate import ZhDate  # 农历换算用，未装则农历相关字段显示 -
except ImportError:
    ZhDate = None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")

# 早安问候语池：每人每天随机取一条（配合模板里的 {{name.DATA}} 和 {{greeting.DATA}}）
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

# 鼓励语池：每人每天随机取一条，填进模板的 {{note_ch.DATA}}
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

# WMO 标准天气码 -> 中文（Open-Meteo 用）
WMO_MAP = {
    0: "晴", 1: "基本晴", 2: "局部多云", 3: "阴",
    45: "雾", 48: "雾凇",
    51: "毛毛雨", 53: "毛毛雨", 55: "毛毛雨",
    56: "冻毛毛雨", 57: "冻毛毛雨",
    61: "小雨", 63: "中雨", 65: "大雨",
    66: "冻雨", 67: "冻雨",
    71: "小雪", 73: "中雪", 75: "大雪", 77: "霰",
    80: "小阵雨", 81: "阵雨", 82: "强阵雨",
    85: "小阵雪", 86: "阵雪",
    95: "雷阵雨", 96: "雷阵雨伴冰雹", 99: "雷阵雨伴冰雹",
}

# 蒲福风级上限（km/h），Open-Meteo 风速转风力等级用
BEAUFORT = [1, 5, 11, 19, 28, 38, 49, 61, 74, 88, 102, 117]

WEEK = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]


def load_config():
    if not os.path.exists(CONFIG_FILE):
        print("[ERROR] 找不到 config.json，请复制 config.example.json 为 config.json 并填写")
        sys.exit(1)
    with open(CONFIG_FILE, encoding="utf-8") as f:
        cfg = json.load(f)
    if not cfg.get("users"):
        print("[ERROR] config.json 里 users 为空，至少要有一个接收人")
        sys.exit(1)
    return cfg


def get_access_token(app_id, app_secret):
    r = requests.get(
        "https://api.weixin.qq.com/cgi-bin/token",
        params={"grant_type": "client_credential", "appid": app_id, "secret": app_secret},
        timeout=15,
    ).json()
    if "access_token" not in r:
        print("[ERROR] 获取 access_token 失败，请检查 app_id / app_secret:", r)
        sys.exit(1)
    return r["access_token"]


def cnum(text):
    """从 '18°C' / '18' 之类的字符串里取数字，取不到返回 None。"""
    try:
        return float(str(text).replace("°C", "").strip())
    except (TypeError, ValueError):
        return None


def dress_advice(low, high):
    """按今日最低/最高温给一句穿衣建议。"""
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


def lunar_text(today):
    """公历转农历文案，如 '十一月十二'；zhdate 不可用或失败时返回空。"""
    if ZhDate is None:
        return ""
    try:
        return ZhDate.from_datetime(datetime(today.year, today.month, today.day)).chinese
    except Exception:
        return ""


def wind_dir_cn(deg):
    """风向角度转中文方位（八方位）。"""
    try:
        idx = int((float(deg) + 22.5) // 45) % 8
    except (TypeError, ValueError):
        return "-"
    return ["北风", "东北风", "东风", "东南风", "南风", "西南风", "西风", "西北风"][idx]


def beaufort(kmh):
    """风速 km/h 转风力等级。"""
    try:
        v = float(kmh)
    except (TypeError, ValueError):
        return "-"
    for i, upper in enumerate(BEAUFORT, start=1):
        if v < upper:
            return str(i)
    return "12"


def get_weather_amap(city, key):
    """高德地图 API（默认）：免费 key，区县级精准，返回中文。
    地理编码转 adcode，实况（extensions=base）+ 今日预报（extensions=all）。"""
    if not key:
        print("[ERROR] 高德天气需要 key（环境变量 AMAP_KEY 或 config 的 amap_key），"
              "免费注册：https://lbs.amap.com/ （创建应用-添加 Key-选 Web服务）")
        return None
    try:
        geo = requests.get(
            "https://restapi.amap.com/v3/geocode/geo",
            params={"address": city, "key": key},
            timeout=15,
        ).json()
        geocodes = geo.get("geocodes")
        if geo.get("status") != "1" or not geocodes:
            print("[ERROR] 高德地理编码失败 {}: {}".format(city, geo.get("info")))
            return None
        adcode = geocodes[0]["adcode"]
    except Exception as e:
        print("[ERROR] 高德地理编码请求异常:", e)
        return None
    result = {"region": city}
    live = {}
    try:
        live = requests.get(
            "https://restapi.amap.com/v3/weather/weatherInfo",
            params={"city": adcode, "key": key, "extensions": "base"},
            timeout=15,
        ).json()
        if live.get("status") == "1" and live.get("lives"):
            now = live["lives"][0]
            wind = now.get("winddirection", "-")
            result.update({
                "weather": now.get("weather", "未知"),
                "temp": "{}\N{DEGREE SIGN}C".format(now.get("temperature", "-")),
                "wind_dir": (wind + "风") if wind and wind != "-" else "-",
                "wind_power": "{}".format(now.get("windpower", "-")),
                "humidity": "{}%".format(now.get("humidity", "-")),
            })
        fc = requests.get(
            "https://restapi.amap.com/v3/weather/weatherInfo",
            params={"city": adcode, "key": key, "extensions": "all"},
            timeout=15,
        ).json()
        if fc.get("status") == "1" and fc.get("forecasts"):
            today_fc = fc["forecasts"][0]["casts"][0]
            result["high"] = "{}\N{DEGREE SIGN}C".format(today_fc.get("daytemp", "-"))
            result["low"] = "{}\N{DEGREE SIGN}C".format(today_fc.get("nighttemp", "-"))
    except Exception as e:
        print("[ERROR] 高德天气请求异常:", e)
        return None
    if "weather" not in result:
        print("[ERROR] 高德天气查询失败 {}: {}".format(city, live.get("info")))
        return None
    return result


def get_weather_open_meteo(city):
    """Open-Meteo（备选）：无需注册无需 Key。免费地理编码接口转经纬度。"""
    try:
        geo = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": city, "count": 1, "language": "zh", "format": "json"},
            timeout=15,
        ).json()
        results = geo.get("results")
        if not results:
            print("[ERROR] Open-Meteo 找不到城市「{}」，建议改用高德源".format(city))
            return None
        lat, lon = results[0]["latitude"], results[0]["longitude"]
    except Exception as e:
        print("[ERROR] 城市查询请求异常:", e)
        return None
    try:
        r = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,relative_humidity_2m,weather_code,wind_direction_10m,wind_speed_10m",
                "daily": "temperature_2m_max,temperature_2m_min",
                "timezone": "Asia/Shanghai",
            },
            timeout=15,
        ).json()
        cur, daily = r.get("current"), r.get("daily")
    except Exception as e:
        print("[ERROR] 天气查询请求异常:", e)
        return None
    if not cur:
        print("[ERROR] 天气查询失败 {}:".format(city), r)
        return None
    result = {
        "region": city,
        "weather": WMO_MAP.get(cur.get("weather_code"), "未知"),
        "temp": "{:.0f}\N{DEGREE SIGN}C".format(float(cur["temperature_2m"])),
        "wind_dir": wind_dir_cn(cur.get("wind_direction_10m")),
        "wind_power": beaufort(cur.get("wind_speed_10m")),
        "humidity": "{}%".format(cur.get("relative_humidity_2m", "-")),
    }
    if daily:
        result["high"] = "{:.0f}\N{DEGREE SIGN}C".format(float(daily["temperature_2m_max"][0]))
        result["low"] = "{:.0f}\N{DEGREE SIGN}C".format(float(daily["temperature_2m_min"][0]))
    return result


def get_weather_qweather(city, key, api_host):
    """和风天气（备选）：新版走专用 API Host + X-QW-Api-Key 头；不填 host 则走旧版 devapi。"""
    if not key:
        print("[ERROR] 和风天气需要 key（环境变量 QWEATHER_KEY 或 config 的 weather_key）")
        return None
    headers = {"User-Agent": "daily-reminder-v2"}
    if api_host:
        base = api_host.rstrip("/")
        geo_url = base + "/geo/v2/city/lookup"
        now_url = base + "/v7/weather/now"
        headers["X-QW-Api-Key"] = key
        geo_params = {"location": city}
    else:
        geo_url = "https://geoapi.qweather.com/v2/city/lookup"
        now_url = "https://devapi.qweather.com/v7/weather/now"
        geo_params = {"location": city, "key": key}
    try:
        geo = requests.get(geo_url, params=geo_params, headers=headers, timeout=15).json()
    except Exception as e:
        print("[ERROR] 城市查询请求异常:", e)
        return None
    if geo.get("code") != "200" or not geo.get("location"):
        print("[ERROR] 城市查询失败 {}: code={}".format(city, geo.get("code")))
        return None
    location_id = geo["location"][0]["id"]
    now_params = {"location": location_id} if api_host else {"location": location_id, "key": key}
    try:
        now = requests.get(now_url, params=now_params, headers=headers, timeout=15).json()
    except Exception as e:
        print("[ERROR] 天气查询请求异常:", e)
        return None
    if now.get("code") != "200":
        print("[ERROR] 天气查询失败 {}: code={}".format(city, now.get("code")))
        return None
    d = now["now"]
    return {
        "region": city,
        "weather": d.get("text", "未知"),
        "temp": "{}\N{DEGREE SIGN}C".format(d.get("temp", "-")),
        "wind_dir": d.get("windDir", "-"),
        "wind_power": "{}".format(d.get("windScale", "-")),
        "humidity": "{}%".format(d.get("humidity", "-")),
    }


def next_birthday_days(birthday, today):
    """距离下次生日的天数，当天为 0。生日前加 r 表示农历，如 r2003-10-20。"""
    lunar = birthday.startswith("r")
    if lunar:
        birthday = birthday[1:]
        if ZhDate is None:
            raise RuntimeError("使用了农历生日，但未安装 zhdate（pip install zhdate）")
    parts = [int(x) for x in birthday.split("-")]
    month, day = parts[1], parts[2]
    if lunar:
        this_year = ZhDate(today.year, month, day).to_datetime().date()
    else:
        this_year = date(today.year, month, day)
    if today == this_year:
        return 0
    if today > this_year:
        this_year = (ZhDate(today.year + 1, month, day).to_datetime().date()
                     if lunar else date(today.year + 1, month, day))
    return (this_year - today).days


def color():
    return "#" + "%06x" % random.randint(0, 0xFFFFFF)


def send_message(cfg, user, token, today, weather):
    name = user.get("name", "朋友")
    love_day = "-"
    love_date = user.get("love_date") or cfg.get("love_date")
    if love_date:
        y, m, d = (int(x) for x in love_date.split("-"))
        love_day = str((today - date(y, m, d)).days)
    birthdays = user.get("birthdays", [])
    birthday_fields = []
    for b in birthdays[:2]:
        try:
            days = next_birthday_days(b["birthday"], today)
            text = "🎂 今天{}生日哦，祝{}生日快乐！".format(b["name"], b["name"]) if days == 0 \
                else "🎂 距离{}的生日还有{}天".format(b["name"], days)
        except Exception as e:
            print("[WARN] 生日计算失败({}): {}".format(b.get("name"), e))
            text = ""
        birthday_fields.append(text)
    while len(birthday_fields) < 2:
        birthday_fields.append("")

    low, high = weather.get("low", "-"), weather.get("high", "-")
    data = {
        "date": {"value": "{} {}".format(today, WEEK[today.weekday()]), "color": color()},
        "week": {"value": WEEK[today.weekday()], "color": color()},
        "lunar": {"value": lunar_text(today) or "-", "color": color()},
        "region": {"value": weather.get("region", "-"), "color": color()},
        "weather": {"value": weather.get("weather", "-"), "color": color()},
        "temp": {"value": weather.get("temp", "-"), "color": color()},
        "low_temp": {"value": low, "color": color()},
        "high_temp": {"value": high, "color": color()},
        "wind_dir": {"value": weather.get("wind_dir", "-"), "color": color()},
        "wind_power": {"value": weather.get("wind_power", "-"), "color": color()},
        "humidity": {"value": weather.get("humidity", "-"), "color": color()},
        "dress": {"value": dress_advice(low, high) or "-", "color": color()},
        "name": {"value": name, "color": color()},
        "greeting": {"value": random.choice(GREETINGS), "color": color()},
        "love_day": {"value": love_day, "color": color()},
        "birthday1": {"value": birthday_fields[0], "color": color()},
        "birthday2": {"value": birthday_fields[1], "color": color()},
        "note_en": {"value": user.get("note_en", cfg.get("note_en", "")), "color": color()},
        "note_ch": {"value": user.get("note_ch", "") or random.choice(ENCOURAGEMENTS), "color": color()},
    }
    payload = {
        "touser": user["openid"],
        "template_id": cfg["template_id"],
        "url": "http://weixin.qq.com/download",
        "topcolor": "#FF0000",
        "data": data,
    }
    try:
        resp = requests.post(
            "https://api.weixin.qq.com/cgi-bin/message/template/send",
            params={"access_token": token},
            json=payload,
            timeout=15,
        ).json()
    except Exception as e:
        print("[ERROR] 推送请求异常({}):".format(name), e)
        return False
    errcode = resp.get("errcode")
    if errcode == 0:
        print("[OK] 已推送给 {}（{}）".format(name, weather.get("region", "-")))
        return True
    tips = {
        40003: "openid 无效（检查是否为该测试号关注者的 openid）",
        40037: "template_id 无效",
        43004: "该用户未关注测试号",
    }
    print("[ERROR] 推送失败({}): {} {}".format(name, errcode, tips.get(errcode, resp)))
    return False


def main():
    cfg = load_config()
    app_id = os.environ.get("WECHAT_APP_ID") or cfg.get("app_id", "")
    app_secret = os.environ.get("WECHAT_APP_SECRET") or cfg.get("app_secret", "")
    weather_key = os.environ.get("QWEATHER_KEY") or cfg.get("weather_key", "")
    if not app_id or not app_secret:
        print("[ERROR] 缺少 app_id / app_secret（环境变量 WECHAT_APP_ID / WECHAT_APP_SECRET 或 config.json）")
        sys.exit(1)
    if not cfg.get("template_id"):
        print("[ERROR] 缺少 template_id，请在测试号后台创建模板消息后填入")
        sys.exit(1)

    provider = cfg.get("weather_provider", "amap")
    amap_key = os.environ.get("AMAP_KEY") or cfg.get("amap_key", "")
    token = get_access_token(app_id, app_secret)
    today = date.today()
    weather_cache = {}
    ok = fail = 0
    for user in cfg["users"]:
        city = user.get("city") or cfg.get("region") or "北京"
        if city not in weather_cache:
            if provider == "qweather":
                w = get_weather_qweather(city, weather_key, cfg.get("weather_api_host", ""))
            elif provider == "open-meteo":
                w = get_weather_open_meteo(city)
            else:
                w = get_weather_amap(city, amap_key)
            weather_cache[city] = w
        w = weather_cache[city]
        if w is None:
            fail += 1
            continue
        if send_message(cfg, user, token, today, w):
            ok += 1
        else:
            fail += 1
    print("[DONE] 成功 {} 人，失败 {} 人，共 {} 人".format(ok, fail, len(cfg["users"])))
    if fail:
        sys.exit(1)


if __name__ == "__main__":
    main()
