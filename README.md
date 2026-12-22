# 桌寵小工具助手

住在 Windows 桌面上的小夥伴。可以換成自己的 Live2D 模型，也能幫忙記待辦、看日曆、計時、轉 PDF，還可以串接 AI 聊天。

## 開始使用

1. 安裝 [Python](https://www.python.org/downloads/) 3.11 以上版本。
2. 下載這個專案（綠色的 Code 按鈕 → Download ZIP），解壓縮。
3. 點兩下 `start.bat`。第一次會自動安裝需要的套件，請等幾分鐘。

想從終端機執行、直接看到錯誤訊息的話：

```
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## 怎麼操作

| 動作 | 效果 |
| --- | --- |
| 點一下 | 桌寵會有反應 |
| 點兩下 | 打開工具面板 |
| 按住拖曳 | 移動位置 |
| 滾輪 | 放大、縮小 |
| 右鍵 | 選單（也可以從右下角的系統匣開啟） |
| 把檔案拖到桌寵身上 | 準備轉成 PDF |

## 功能

- **Live2D**：在「設定」匯入模型資料夾，支援 Cubism 3 以上（有 `.model3.json` 的模型）。沒有模型時會使用內建的貓咪。
- **待辦**：可以設定提醒時間，以及每天、每週、每月重複。
- **日曆**：查看每天的待辦和行程，時間到會提醒。
- **計時器**：番茄鐘等常用時間，也能自訂，可以同時跑很多個。
- **轉 PDF**：圖片、文字、Markdown 可以直接轉。Word、Excel、PowerPoint 需要電腦上有 Microsoft Office 或 LibreOffice。也可以把多個檔案合併成一份。
- **AI 聊天（選用）**：在「設定」選 Claude，或任何 OpenAI 相容的服務（OpenAI、Gemini、本機的 Ollama）。沒有設定時，其他功能都能正常使用。

提醒只會在程式執行時跳出；關機期間錯過的，下次開啟會補通知。

## 資料存在哪裡

待辦、設定、聊天紀錄和匯入的模型都在 `%LOCALAPPDATA%\desktop-partner`。API 金鑰由 Windows 認證管理員保管，不會寫進檔案。使用 AI 聊天時，對話內容會傳給你選擇的服務。

## 想了解程式怎麼寫

請看[學習導覽](docs/學習導覽.md)。

## Live2D 授權

這個專案透過 [live2d-py](https://github.com/EasyLive2D/live2d-py) 使用 Live2D Cubism SDK，SDK 受 Live2D 公司的授權條款約束。如果要公開發行讓別人匯入任意模型的程式，可能屬於需要另外簽約的「Expandable Application」，請先查看[官方說明](https://www.live2d.com/en/sdk/license/)。模型本身也各有使用條款。
