FAQS = [
    {
        "intent": "room",
        "keywords": ("room", "bed", "allocation", "room transfer", "部屋", "ベッド", "部屋割り"),
        "en": "Room availability is managed by the warden. Sign in to view your assigned room, or contact the hostel office to request a room change.",
        "ja": "空室と部屋割りは管理担当者が管理しています。割り当て済みの部屋はログイン後に確認し、部屋変更はホステル事務室へご相談ください。"
    },
    {
        "intent": "fee",
        "keywords": ("fee", "payment", "pay", "due", "料金", "費用", "支払い", "請求"),
        "en": "Sign in to view your fee records and due dates. Contact the hostel office if a payment record looks incorrect. This assistant cannot collect payments.",
        "ja": "ログインすると料金記録と支払期限を確認できます。支払記録に誤りがある場合は事務室へご連絡ください。このアシスタントは支払いを受け付けません。"
    },
    {
        "intent": "complaint",
        "keywords": ("complaint", "repair", "maintenance", "issue", "problem", "苦情", "修理", "故障", "問題"),
        "en": "Submit a complaint from your student portal and choose the closest category. Staff review the AI suggestion; for an urgent safety concern, contact hostel security directly.",
        "ja": "学生ポータルから問題を報告し、最も近いカテゴリを選択してください。AIの提案は職員が確認します。緊急の安全上の問題は警備担当者へ直接ご連絡ください。"
    },
    {
        "intent": "attendance",
        "keywords": ("attendance", "check in", "check out", "record", "出席", "チェックイン", "チェックアウト", "記録"),
        "en": "Attendance records show recorded check-in or check-out events only. They are not continuous location tracking. Ask the warden to correct a record.",
        "ja": "出席記録は記録されたチェックイン・チェックアウトの情報です。継続的な位置追跡ではありません。記録の修正は管理担当者へご相談ください。"
    },
    {
        "intent": "visitor",
        "keywords": ("visitor", "guest", "visit", "visitor pass", "来訪者", "訪問者", "面会"),
        "en": "Visitors must be recorded by hostel security at entry and exit. Ask security about visitor hours and any required identification.",
        "ja": "来訪者の入退館は警備担当者が記録します。面会時間や必要な身分証明書については警備担当者へご確認ください。"
    },
    {
        "intent": "hostel_contact",
        "keywords": ("contact", "warden", "office", "emergency", "連絡", "管理人", "事務室", "緊急"),
        "en": "For account-specific questions, contact the hostel office or warden. In an emergency, use the hostel's posted emergency contact details.",
        "ja": "個人アカウントに関する質問はホステル事務室または管理担当者へご連絡ください。緊急時は掲示されている緊急連絡先をご利用ください。"
    }
]


def answer_question(question, language="en"):
    normalized = question.casefold().strip()
    if not normalized:
        return "Please enter a question." if language != "ja" else "質問を入力してください。"

    ranked = []
    for faq in FAQS:
        score = sum(1 for keyword in faq["keywords"] if keyword in normalized)
        if score:
            ranked.append((score, faq))

    if not ranked:
        if language == "ja":
            return "回答できる情報が見つかりませんでした。ホステル事務室へご相談ください。"
        return "I could not find an approved answer. Please contact the hostel office."

    faq = max(ranked, key=lambda item: item[0])[1]
    return faq["ja"] if language == "ja" else faq["en"]
