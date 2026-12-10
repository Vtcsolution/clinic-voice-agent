// English and Arabic. Words on screen go through tr(): a known English line shows in
// Arabic, anything else (names, the customer's own text) stays as it is.

const AR = {
  // menu
  "Overview": "نظرة عامة", "Pipeline": "مسار الصفقات", "Inbox": "الرسائل", "AI calls": "مكالمات الذكاء الاصطناعي", "Follow-ups": "المتابعات",
  "Reminders": "التذكيرات", "Team": "الفريق", "Settings": "الإعدادات", "Grow": "النمو", "Account": "الحساب", "Results": "النتائج",
  "Ads and sources": "الإعلانات والمصادر", "Campaigns": "الحملات", "Automations": "الأتمتة", "Plan": "الباقة", "Platform": "المنصة",
  "Companies": "الشركات", "Connections": "الربط", "Sign out": "تسجيل الخروج", "Change password": "تغيير كلمة المرور",
  "Set a password": "تعيين كلمة مرور", "Open the AI agents page": "افتح صفحة المساعد الذكي",
  // niche words
  "Leads": "العملاء المحتملون", "Lead": "عميل محتمل", "Patients": "المرضى", "Patient": "مريض", "Clients": "العملاء", "Client": "عميل",
  "Customers": "العملاء", "Customer": "عميل", "Viewings": "المعاينات", "Viewing": "معاينة", "Appointments": "المواعيد", "Appointment": "موعد",
  "Bookings": "الحجوزات", "Booking": "حجز", "Test drives": "تجارب القيادة", "Test drive": "تجربة قيادة", "Meetings": "الاجتماعات", "Meeting": "اجتماع",
  "Properties": "العقارات", "Property": "عقار", "Treatments": "العلاجات", "Treatment": "علاج", "Services": "الخدمات", "Service": "خدمة",
  "Cars": "السيارات", "Car": "سيارة", "Agent": "الوكيل", "Agents": "الوكلاء", "Doctor": "الطبيب", "Doctors": "الأطباء", "Stylist": "المصففة",
  "Stylists": "المصففات", "Sales advisor": "مستشار المبيعات", "Sales advisors": "مستشارو المبيعات",
  // stages and marks
  "New": "جديد", "New enquiry": "استفسار جديد", "Contacted": "تم التواصل", "Viewing booked": "تم حجز معاينة", "Offer made": "تم تقديم عرض",
  "Deal closed": "تمت الصفقة", "Lost": "خسارة", "Booked": "محجوز", "Visited": "تمت الزيارة", "Follow-up due": "متابعة مستحقة",
  "Regular patient": "مريض دائم", "Regular": "عميل دائم", "Test drive booked": "تم حجز تجربة قيادة", "Quote sent": "تم إرسال عرض السعر",
  "Sold / rented": "تم البيع / التأجير", "Meeting booked": "تم حجز اجتماع", "Proposal sent": "تم إرسال العرض", "Won": "تم الفوز",
  "Hot": "ساخن", "Follow up": "متابعة", "Cold": "بارد", "Not marked": "غير مصنف", "Late": "متأخر", "Do not call": "لا تتصل",
  "No offers or follow-ups": "بدون عروض أو متابعات", "Follow-ups running": "المتابعات تعمل",
  // sources
  "Call": "مكالمة", "Website chat": "محادثة الموقع", "WhatsApp": "واتساب", "Meta ad": "إعلان ميتا", "Portal": "بوابة عقارية", "Form": "نموذج",
  "Added by hand": "أضيف يدوياً", "Import": "استيراد", "Walk-in": "زيارة مباشرة", "Referral": "توصية", "Website": "الموقع",
  // buttons
  "Save": "حفظ", "Cancel": "إلغاء", "Close": "إغلاق", "Add": "إضافة", "Edit": "تعديل", "Delete": "حذف", "Send": "إرسال", "Export": "تصدير",
  "Book": "احجز", "Open contact": "افتح جهة الاتصال", "Add note": "أضف ملاحظة", "Add follow-up": "أضف متابعة", "AI call": "مكالمة ذكية",
  "Call now": "اتصل الآن", "Take over": "استلم المحادثة", "Hand back to AI": "أعدها للمساعد الذكي", "Previous week": "الأسبوع السابق",
  "This week": "هذا الأسبوع", "Next week": "الأسبوع القادم", "Mark done": "تم", "No-show": "لم يحضر", "Cancel it": "ألغِ الحجز",
  "Book again": "احجز مجدداً", "Deposit paid": "تم دفع العربون", "Deposit asked": "طُلب العربون", "Deposit not paid": "العربون غير مدفوع",
  "Previous": "السابق", "Next": "التالي", "Copy code": "انسخ الكود", "Copy link": "انسخ الرابط", "Copy address": "انسخ العنوان",
  "Copy message": "انسخ الرسالة", "Copy page link": "انسخ رابط الصفحة", "Save settings": "احفظ الإعدادات", "Save WhatsApp": "احفظ واتساب",
  "Save automations": "احفظ الأتمتة", "Save Facebook and Instagram": "احفظ فيسبوك وإنستغرام", "Test and save mailbox": "اختبر واحفظ البريد",
  "Read my website": "اقرأ موقعي", "New campaign": "حملة جديدة", "Start sending": "ابدأ الإرسال", "Stop": "إيقاف", "Count the people": "احسب العدد",
  "Add spend": "أضف الإنفاق", "Change": "تغيير", "Add a person": "أضف شخصاً", "Switch off": "إيقاف", "Switch on": "تشغيل",
  "Pay for this plan": "ادفع لهذه الباقة", "Ask for this plan": "اطلب هذه الباقة", "Send on WhatsApp": "أرسل على واتساب", "Confirmed": "مؤكد",
  "Who is waiting for this?": "من ينتظر هذا؟", "Open the board": "افتح اللوحة", "Calendar": "التقويم", "All follow-ups": "كل المتابعات",
  "Try the AI agents": "جرّب المساعد الذكي",
  // titles and labels
  "Latest activity": "آخر النشاطات", "Follow-ups to do": "متابعات مطلوبة", "Hot right now": "ساخن الآن", "AI calls this week": "مكالمات هذا الأسبوع",
  "Booked by the AI": "حجزها المساعد الذكي", "Unread messages": "رسائل غير مقروءة", "Open follow-ups": "متابعات مفتوحة", "Details": "التفاصيل",
  "Timeline": "السجل", "Calls": "المكالمات", "Chats": "المحادثات", "Name": "الاسم", "Phone": "الهاتف", "Email": "البريد الإلكتروني",
  "Stage": "المرحلة", "Value": "القيمة", "Wants": "يريد", "Came from": "المصدر", "Last": "آخر نشاط", "Notes": "ملاحظات", "Price": "السعر",
  "Title": "العنوان", "Category": "الفئة", "Day": "اليوم", "Time": "الوقت", "For": "لأجل", "Role": "الدور", "Owner": "المالك", "Message": "الرسالة",
  "Looked after by": "المسؤول", "What they want": "ماذا يريد", "Nothing here yet.": "لا يوجد شيء بعد.", "Nothing yet.": "لا يوجد شيء بعد.",
  "No one matches.": "لا توجد نتائج.", "Loading...": "جارٍ التحميل...", "Saved.": "تم الحفظ.", "Added.": "تمت الإضافة.", "Deleted.": "تم الحذف.",
  "Copied.": "تم النسخ.", "Closed": "مغلق", "All": "الكل", "AI answering": "المساعد الذكي يرد", "Person answering": "موظف يرد",
  "Business": "النشاط التجاري", "Opening hours": "ساعات العمل", "AI agents": "المساعدون الأذكياء", "Channels": "القنوات", "On": "يعمل", "Off": "متوقف",
  "Put the AI on your website": "ضع المساعد الذكي في موقعك", "Facebook and Instagram": "فيسبوك وإنستغرام",
  "Leads from portals by email": "عملاء من البوابات عبر البريد", "Leads from your own website form": "عملاء من نموذج موقعك",
  "Bookings in your phone calendar": "الحجوزات في تقويم هاتفك", "Fill everything from your website": "املأ كل شيء من موقعك",
  "Monday": "الاثنين", "Tuesday": "الثلاثاء", "Wednesday": "الأربعاء", "Thursday": "الخميس", "Friday": "الجمعة", "Saturday": "السبت", "Sunday": "الأحد",
  // results and ads
  "Hot leads": "عملاء ساخنون", "Calls answered by the AI": "مكالمات ردّ عليها المساعد", "Calls outside opening hours": "مكالمات خارج ساعات العمل",
  "Chats answered by the AI": "محادثات ردّ عليها المساعد", "Worth of the AI's bookings": "قيمة حجوزات المساعد", "Staff hours saved": "ساعات عمل تم توفيرها",
  "Won in this time": "صفقات ناجحة في هذه الفترة", "Confirmed by a reply": "تأكيدات بالرد", "No-shows": "لم يحضروا", "How to read this": "كيف تقرأ هذه الأرقام",
  "By ad": "حسب الإعلان", "By source": "حسب المصدر", "Campaign / ad": "الحملة / الإعلان", "Source": "المصدر", "Spend": "الإنفاق",
  "Cost per lead": "تكلفة العميل المحتمل", "Cost per booking": "تكلفة الحجز", "7 days": "7 أيام", "30 days": "30 يوماً", "90 days": "90 يوماً",
  "Where leads come from, what they turn into, and what each one costs.": "من أين يأتي العملاء، وإلى ماذا يتحولون، وكم يكلف كل واحد.",
  // campaigns and automations
  "Campaign": "الحملة", "Template": "القالب", "People": "الأشخاص", "Sent": "أُرسلت", "Failed": "فشلت", "Sending": "جارٍ الإرسال", "Stopped": "متوقفة",
  "No campaign yet.": "لا توجد حملات بعد.", "Good to know": "معلومات مهمة", "people will get it.": "شخص سيستلمها.",
  "1. Answer every new lead within a minute": "1. الرد على كل عميل جديد خلال دقيقة", "2. Rescue missed calls": "2. استرجاع المكالمات الفائتة",
  "3. Follow up until they answer": "3. المتابعة حتى يردّوا", "4. Ask for a review after every visit": "4. طلب تقييم بعد كل زيارة",
  "5. Bring people back": "5. إعادة العملاء", "6. Deposits and payments": "6. العربون والمدفوعات", "7. Weekly report": "7. التقرير الأسبوعي",
  "Template after 24 hours": "القالب بعد 24 ساعة", "Your Google review link": "رابط تقييمك على جوجل", "Your payment link": "رابط الدفع الخاص بك",
  // plan
  "This month": "هذا الشهر", "AI call minutes": "دقائق المكالمات الذكية", "AI chat replies": "ردود المحادثة الذكية", "Your plan": "باقتك",
  " a month": " شهرياً",
  "Every call the AI agent took or made, with a summary, a lead mark and the next step.": "كل مكالمة أجراها أو استقبلها المساعد الذكي، مع ملخص وتصنيف والخطوة التالية.",
  "Call-backs and next steps, from the AI agents and from the team.": "معاودة الاتصال والخطوات التالية، من المساعد الذكي ومن الفريق.",
  "Everyone who can open this dashboard.": "كل من يستطيع فتح لوحة التحكم.",
  "The business, its hours, and what the AI agents know.": "النشاط التجاري وساعات عمله وما يعرفه المساعد الذكي.",
  "Drag a card to move it to the next stage.": "اسحب البطاقة لنقلها إلى المرحلة التالية.",
  "Website chat, WhatsApp, Messenger and Instagram in one place. The AI answers until a person replies.": "محادثة الموقع وواتساب وماسنجر وإنستغرام في مكان واحد. المساعد الذكي يرد حتى يرد موظف.",
};

let current = localStorage.getItem("lang") || "en";

function apply() {
  document.documentElement.lang = current;
  document.documentElement.dir = current === "ar" ? "rtl" : "ltr";
}
apply();

export const lang = () => current;
export function setLang(code) {
  current = code === "ar" ? "ar" : "en";
  localStorage.setItem("lang", current);
  apply();
}
export function tr(text) {
  if (current !== "ar") return text;
  return AR[text] ?? AR[text.trim()] ?? text;
}
