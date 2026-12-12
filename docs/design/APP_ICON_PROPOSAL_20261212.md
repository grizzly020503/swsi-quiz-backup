# App 圖示更換提案（2026-12-12）

狀態：**提案，尚未更換**。正式圖示（`cdn/icons/`、`cdn/apple-touch-icon.png`、`cdn/manifest.json`）都沒有改。

## 為什麼要改

現在的圖示是淡橘色背景上，一個戴學士帽的笑臉：

![現在的圖示](../../cdn/icons/icon-512.png)

問題有三個：

1. **顏色和網站不一致。** 網站主色是墨綠 `#4F7E76`（`manifest.json` 的 `theme_color`），圖示卻是淡橘色。
2. **風格偏幼。** 笑臉加學士帽比較像兒童學習 App，跟國考題庫的定位不合。
3. **在手機桌面不好認。** 主體只占畫面中間一小塊、顏色淡，縮小到約 60px 時很難一眼找到。

## 三個方案

三個方案都用網站原本的顏色：墨綠 `#4F7E76`、米白 `#FBF8F1`／`#F6F1E7`、金色 `#D9A441`。

![比較圖](app_icon_20261212/comparison.png)

比較圖上排是大圖，下排模擬放在淺色和深色手機桌面上，大約 60px。

| 方案 | 內容 | 優點 | 缺點 |
|---|---|---|---|
| A 「社」字印章 | 墨綠底、米白宋體「社」、外框 | 縮小後仍清楚；有正式感；和其他 App 不會撞 | 只有一個字，第一次看到不一定知道是題庫 |
| B 書本＋勾勾 | 墨綠底、打開的書、金色勾 | 一看就知道是讀書、答題 | 學習類 App 常見，比較沒有辨識度 |
| C 「社工題庫」文字 | 米白底、墨綠粗體四個字 | 最直接 | 縮小後四個字擠在一起，不好認 |

單張圖檔：

- [A：option_a_seal.png](app_icon_20261212/option_a_seal.png)
- [B：option_b_book.png](app_icon_20261212/option_b_book.png)
- [C：option_c_text.png](app_icon_20261212/option_c_text.png)

原始檔是 [source_icons.html](app_icon_20261212/source_icons.html)，字體用 Google Fonts 的 Noto Serif TC／Noto Sans TC。

**建議：A。** 不過這是設計判斷，沒有做過使用者測試。

## 若決定更換，實作要注意

- **要更新的尺寸：**
  - `icons/icon-192.png` 和 `icons/icon-512.png`（用途 `any`）。
  - `apple-touch-icon.png`（180×180，iOS 會自己加圓角，所以圖本身要是直角方形、不透明）。
- **Android maskable 圖示：** 系統可能把圖示裁成圓形，只保證中間 80% 的區域會留下來。
  - A 的外框目前離邊緣約 15%，裁成圓形時四個角會被切掉。
  - 因此 maskable 版本要另外做：外框縮進安全區，或拿掉外框。
  - `manifest.json` 要分開列出 `any` 和 `maskable` 兩組檔案。
- **快取：**
  - 已加到手機桌面的使用者，不一定會馬上看到新圖示。
  - iOS 通常要刪掉再重新加入主畫面；Android 會在 manifest 更新後的某個時間點自動換。
  - 若 service worker 有快取圖示檔，要一起更新快取版本。
- **檢查：** 在 iPhone（Safari 16 以上）和 Android Chrome 上，各實際加入主畫面確認一次。

## 給審查者的問題

1. A、B、C 哪一個比較好？有沒有其他方向？
2. 用「社」單字，會不會讓人誤會成別的社團或社區 App？
3. 墨綠配米白，放在深色桌面上的對比夠不夠？
