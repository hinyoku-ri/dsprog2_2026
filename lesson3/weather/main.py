import flet as ft
import httpx

# 気象庁APIのURL
AREA_URL = "https://www.jma.go.jp/bosai/common/const/area.json"
FORECAST_URL = "https://www.jma.go.jp/bosai/forecast/data/forecast/{}.json"

# 単独の予報ファイルがない地域は、まとめて発表している地域のコードを使う
CODE_MAP = {
    "014030": "014100",  # 十勝地方 → 釧路・根室地方のファイル
    "460040": "460100",  # 奄美地方 → 鹿児島県のファイル
}

# 天気コード → 天気の名前（よく使われるもの）
WEATHER_NAMES = {
    "100": "晴", "101": "晴時々曇", "102": "晴一時雨", "103": "晴時々雨",
    "104": "晴一時雪", "105": "晴時々雪", "110": "晴後時々曇", "111": "晴後曇",
    "112": "晴後一時雨", "113": "晴後時々雨", "114": "晴後雨",
    "115": "晴後一時雪", "116": "晴後時々雪", "117": "晴後雪",
    "200": "曇", "201": "曇時々晴", "202": "曇一時雨", "203": "曇時々雨",
    "204": "曇一時雪", "205": "曇時々雪", "206": "曇一時雨か雪",
    "207": "曇時々雨か雪", "209": "霧", "210": "曇後時々晴", "211": "曇後晴",
    "212": "曇後一時雨", "213": "曇後時々雨", "214": "曇後雨",
    "215": "曇後一時雪", "216": "曇後時々雪", "217": "曇後雪",
    "218": "曇後雨か雪",
    "300": "雨", "301": "雨時々晴", "302": "雨時々止む", "303": "雨時々雪",
    "308": "雨で暴風を伴う", "311": "雨後晴", "313": "雨後曇", "315": "雨後雪",
    "400": "雪", "401": "雪時々晴", "402": "雪時々止む", "403": "雪時々雨",
    "406": "風雪強い", "411": "雪後晴", "413": "雪後曇", "414": "雪後雨",
}
# 上の表にないコードは、最初の数字で大まかに判断する
WEATHER_GROUPS = {"1": "晴", "2": "曇", "3": "雨", "4": "雪"}
WEATHER_ICONS = {"晴": "☀️", "曇": "☁️", "雨": "☔", "雪": "⛄", "霧": "🌫️"}


def get_json(url):
    """URLからJSONを取得する"""
    response = httpx.get(url, timeout=10)
    response.raise_for_status()
    return response.json()


def weather_name(code):
    return WEATHER_NAMES.get(code) or WEATHER_GROUPS.get(code[:1], "不明")


def weather_icon(name):
    """天気の名前に出てくる順にアイコンを最大2つ並べる"""
    icons = [WEATHER_ICONS[c] for c in name if c in WEATHER_ICONS]
    return "".join(icons[:2]) or "❓"


def find_area(areas, code):
    """奄美・十勝などは自分の地域の行を、それ以外は先頭の行を使う"""
    for area in areas:
        if area["area"]["code"] == code:
            return area
    return areas[0]


def parse_forecast(data, code):
    """予報のJSONを {日付: {code, min, max}} の形にまとめる"""
    days = {}

    def day(time):
        return days.setdefault(time[:10], {"code": "", "min": "", "max": ""})

    # 週間予報（data[1]）：天気と最低・最高気温
    if len(data) > 1:
        weather, temp = data[1]["timeSeries"][:2]
        area = find_area(weather["areas"], code)
        for time, w in zip(weather["timeDefines"], area["weatherCodes"]):
            day(time)["code"] = w
        # 気温は観測地点ごとなので、天気と同じ順番の行を使う
        index = weather["areas"].index(area)
        area = temp["areas"][min(index, len(temp["areas"]) - 1)]
        for time, low, high in zip(
            temp["timeDefines"], area["tempsMin"], area["tempsMax"]
        ):
            day(time)["min"] = low
            day(time)["max"] = high

    # 今日〜明後日の予報（data[0]）：新しいのでこちらを優先して上書き
    series = data[0]["timeSeries"]
    area = find_area(series[0]["areas"], code)
    for time, w in zip(series[0]["timeDefines"], area["weatherCodes"]):
        day(time)["code"] = w

    today = data[0]["reportDatetime"][:10]
    if len(series) > 2:
        index = series[0]["areas"].index(area)
        temp = series[2]["areas"][min(index, len(series[2]["areas"]) - 1)]
        for time, t in zip(series[2]["timeDefines"], temp["temps"]):
            if time[11:13] == "09":  # 9時のデータ = 日中の最高気温
                day(time)["max"] = t
            elif time[:10] != today:  # 0時のデータ = 朝の最低気温（今日の分は過ぎている）
                day(time)["min"] = t

    return dict(sorted(days.items()))


def forecast_card(date, info):
    """1日分の天気カード"""
    name = weather_name(info["code"])
    return ft.Card(
        col={"xs": 12, "sm": 6, "md": 4, "lg": 3},
        bgcolor=ft.Colors.WHITE,
        content=ft.Container(
            padding=15,
            content=ft.Column(
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text(date, color=ft.Colors.BLACK, weight=ft.FontWeight.BOLD),
                    ft.Text(weather_icon(name), size=36),
                    ft.Text(name, color=ft.Colors.BLACK),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.CENTER,
                        controls=[
                            ft.Text(f"{info['min'] or '-'}°C", color=ft.Colors.BLUE),
                            ft.Text("/", color=ft.Colors.BLACK),
                            ft.Text(f"{info['max'] or '-'}°C", color=ft.Colors.RED),
                        ],
                    ),
                ],
            ),
        ),
    )


def main(page: ft.Page):
    page.title = "天気予報アプリ"
    page.padding = 0
    page.appbar = ft.AppBar(
        leading=ft.Icon(ft.Icons.WB_SUNNY, color=ft.Colors.WHITE),
        title=ft.Text("天気予報", color=ft.Colors.WHITE),
        bgcolor=ft.Colors.INDIGO_900,
    )

    # 右側：天気予報を表示するエリア
    title = ft.Text(
        "左のリストから地域を選択してください",
        size=20,
        weight=ft.FontWeight.BOLD,
        color=ft.Colors.BLACK,
    )
    cards = ft.ResponsiveRow()

    # 地域がクリックされた時に呼び出される関数
    def area_clicked(e):
        code, name = e.control.data
        title.value = f"{name}の天気を取得中..."
        cards.controls = []
        page.update()
        try:
            data = get_json(FORECAST_URL.format(CODE_MAP.get(code, code)))
            days = parse_forecast(data, code)
            title.value = f"{name}の天気予報"
            cards.controls = [forecast_card(d, info) for d, info in days.items()]
        except Exception as ex:
            title.value = f"天気予報の取得に失敗しました（{type(ex).__name__}）"
        page.update()

    # 左側：地域リスト（地方ごとに開閉できる）
    area_list = ft.ListView(expand=True)
    try:
        areas = get_json(AREA_URL)
        for center_code, center in areas["centers"].items():
            tiles = []
            for code in center["children"]:
                name = areas["offices"][code]["name"]
                tiles.append(
                    ft.ListTile(
                        title=ft.Text(name, color=ft.Colors.WHITE),
                        subtitle=ft.Text(code, color=ft.Colors.WHITE_70),
                        data=(code, name),
                        on_click=area_clicked,
                    )
                )
            area_list.controls.append(
                ft.ExpansionTile(
                    title=ft.Text(center["name"], color=ft.Colors.WHITE),
                    subtitle=ft.Text(center_code, color=ft.Colors.WHITE_70),
                    icon_color=ft.Colors.WHITE,
                    collapsed_icon_color=ft.Colors.WHITE,
                    controls=tiles,
                )
            )
    except Exception as ex:
        title.value = f"地域リストの取得に失敗しました（{type(ex).__name__}）"

    page.add(
        ft.Row(
            expand=True,
            spacing=0,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                ft.Container(
                    width=250, bgcolor=ft.Colors.BLUE_GREY_600, content=area_list
                ),
                ft.Container(
                    expand=True,
                    padding=20,
                    bgcolor=ft.Colors.BLUE_GREY_100,
                    content=ft.Column(
                        scroll=ft.ScrollMode.AUTO, controls=[title, cards]
                    ),
                ),
            ],
        )
    )


if __name__ == "__main__":
    ft.run(main)
