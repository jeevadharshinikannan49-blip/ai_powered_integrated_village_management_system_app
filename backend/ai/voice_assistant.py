def answer_village_question(transcript, metrics):
    """Answer common Tamil and English queries from current database counts."""
    text = (transcript or "").strip().lower()
    if not text:
        return "தயவுசெய்து உங்கள் கேள்வியைச் சொல்லுங்கள்."

    if any(word in text for word in ("complaint", "problem", "புகார்", "பிரச்சனை", "பிரச்சினை")):
        return (
            f"கிராமப் பிரச்சினைகள் மொத்தம் {metrics['problems']} பதிவாகியுள்ளன. "
            f"அவற்றில் உயர் முன்னுரிமை {metrics['high_priority']}."
        )
    if any(word in text for word in ("village", "கிராம", "ஊர்")):
        return (
            f"பிரச்சினைப் பதிவுகளில் {metrics['reported_villages']} கிராமங்கள் "
            f"குறிப்பிடப்பட்டுள்ளன. மொத்தப் பதிவுகள் {metrics['problems']}."
        )
    if any(word in text for word in ("high", "urgent", "முக்கிய", "அவசரம்", "முன்னுரிமை")):
        return f"தற்போது உயர் முன்னுரிமை பிரச்சினைகள் {metrics['high_priority']} உள்ளன."

    return (
        "கிராமப் பிரச்சினைகள், கிராமங்கள் அல்லது முன்னுரிமைகள் பற்றி கேளுங்கள். "
        "உதாரணமாக: உயர் முன்னுரிமை பிரச்சினைகள் எத்தனை?"
    )
