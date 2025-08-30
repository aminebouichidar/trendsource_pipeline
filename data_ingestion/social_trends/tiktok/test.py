import requests

url = "https://ads.tiktok.com/creative_radar_api/v1/product/detail"
params = {
    "id": "601445",
    "month": "2025-01",
    "ecom_type": "l3",
    "period_type": "month",
    "country_code": "GB"
}

headers = {
    "Host": "ads.tiktok.com",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:139.0) Gecko/20100101 Firefox/139.0",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "fr,fr-FR;q=0.8,en-US;q=0.5,en;q=0.3",
    "Accept-Encoding": "gzip, deflate, br, zstd",
    "lang": "en",
    "anonymous-user-id": "026e9111-b471-4ed5-95d5-079f6f63bc0f",
    "web-id": "7502806350399112720",
    "timestamp": "1746896271",
    "user-sign": "7051ff2327773531",
    "Connection": "keep-alive",
    "Referer": "https://ads.tiktok.com/business/creativecenter/product-category/Khimars-601309/pc/en?index=419&level=l3&period=2025-01&type=month&region=GB",
    "Cookie": "msToken=dxqNjCyYi3HMF18J5EE-Qn4bSQzt26yzlmOGquOgPtaZPxxCYEqCbKqYooUi1am2Rz3VYDN7VXrFXhsg6Rdp1lV7nwGzc-taVgHs9hCFMnzpDDUDQSOK1LarxLxOPsDRTblA-Zo=; lang_type=en; ttwid=1%7C0epdEJorSjdbZ1TwoisL32at8WjA0HLlh03NUVnM3lw%7C1746896180%7C17f245b7a983bc19dc2c0be399429a32956f961accbe1db8acd8e403c1e345fc; i18next=en; msToken=LKKbTJdjTNkK_Jlq1toqjxshrccXdq3BVC0fK48Z_ItisRUYfXCzE3fPGivnaM6srqjbFKhmUXD1vh0RdYuwaBr4qDlpVzbQFzc7feM4ClFGPyTIVK1HTW5XCrq-HkkHf4CO7Q==",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "Priority": "u=0",
    "TE": "trailers"
}

response = requests.get(url, headers=headers, params=params)

print("Status Code:", response.status_code)
print("Response JSON:", response.json())
