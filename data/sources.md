# Source documents

The PDFs live in `data/raw/` and are not committed. This file records where each one came from so the corpus can be rebuilt.

- Downloaded: 2026-11-12
- Total: 25 documents (3 with `MADDE` structure, 22 BDDK Board Decisions)
- Board Decision URLs follow the pattern `https://www.bddk.org.tr/Mevzuat/DokumanGetir/<ID>`.
  IDs were taken from the BDDK list page "Resmi Gazetede Yayımlanmayan Kurul Kararları" (`/Mevzuat/Liste/56`).
- For every Board Decision, the decision number and date inside the PDF were checked against the file name.

## Laws and regulations (`MADDE` structure)

| File | Type | Title | Number / date | URL |
|---|---|---|---|---|
| `kanun_banka_kredi.pdf` | Kanun | Banka Kartları ve Kredi Kartları Kanunu | 5464, accepted 23/2/2006, RG 1/3/2006-26095 | https://www.mevzuat.gov.tr/MevzuatMetin/1.5.5464.pdf |
| `yonetmelik_banka_kredi_kartlari.pdf` | Yönetmelik | Banka Kartları ve Kredi Kartları Hakkında Yönetmelik | RG 10/3/2007-26458 (from the mevzuat.gov.tr page, not shown in the PDF) | https://www.mevzuat.gov.tr/File/GeneratePdf?mevzuatNo=11180&mevzuatTur=KurumVeKurulusYonetmeligi&mevzuatTertip=5 |
| `yonetmelik_kredi_islemleri.pdf` | Yönetmelik | Bankaların Kredi İşlemlerine İlişkin Yönetmelik | RG 21/12/2023-32406, in force 1/1/2024 (MADDE 19) | https://www.mevzuat.gov.tr/MevzuatMetin/yonetmelik/7.5.40520.pdf |

## BDDK Board Decisions (Kurul Kararları)

"Official title" is copied from the BDDK list page. `src/chunker.py` reads it from this table and puts it in the chunk header, so keep the column order (file first, official title fifth). "Topic" is our own short summary of the content.

| File | Decision no. | Date | Topic | Official title | ID |
|---|---|---|---|---|---|
| `kurul_11.01.2019_8198.pdf` | 8198 | 11.01.2019 | Kredi kartı taksit süreleri (base decision) | Banka Kartları ve Kredi Kartları Hakkında Yönetmeliğe İlişkin Kurul Kararı | 758 |
| `kurul_17.12.2020_9322.pdf` | 9322 | 17.12.2020 | Kredi kartı taksit süreleri, taşıt kredisi vadeleri | Kredi Vade ve Kredi Kartı Taksit Sınırlarının Değiştirilmesi Hk. Kurul Kararı | 808 |
| `kurul_01.07.2021_9646.pdf` | 9646 | 01.07.2021 | Kredi kartı taksit süreleri, taşıt kredisi vade ve kredi/değer oranı | Kredi Vade ve Kredi Kartı Taksit Sınırları ile Kredi Değer Oranı Değişikliği Hk. Kurul Kararı | 1038 |
| `kurul_21.12.2021_9993.pdf` | 9993 | 21.12.2021 | Cep telefonu: kredi kartı taksiti ve tüketici kredisi vadesi | Tüketici Kredilerine İlişkin Vade Sınırları ile Kredi Kartı Taksit Sınırlarının Değiştirilmesi Hk. Kurul Kararı | 1086 |
| `kurul_09.06.2022_10222.pdf` | 10222 | 09.06.2022 | Kredi kartı asgari ödeme, tüketici kredisi genel vade sınırı | Tüketici Kredileri Genel Vade Sınırının ve Kredi Kartı Asgari Ödeme Oranının Değiştirilmesi Hk. Kurul Kararı | 1121 |
| `kurul_05.01.2023_10479.pdf` | 10479 | 05.01.2023 | Cep telefonu: kredi kartı taksiti ve tüketici kredisi vadesi | Tüketici Kredilerine İlişkin Vade Sınırları ile Kredi Kartı Taksit Sınırlarının Değiştirilmesi Hk. Kurul Kararı | 1155 |
| `kurul_31.07.2023_10631.pdf` | 10631 | 31.07.2023 | Kredi kartı taksiti: yurt dışı seyahat harcamaları | Kredi Kartı Taksit Sınırlarının Değiştirilmesi Hk. Kurul Kararı | 1184 |
| `kurul_24.08.2023_10654.pdf` | 10654 | 24.08.2023 | Kredi kartı taksiti: KKTC istisnası (amends 10631) | Kredi Kartı Taksit Sınırlarının Değiştirilmesi Hk. Kurul Kararı | 1190 |
| `kurul_24.08.2023_10656.pdf` | 10656 | 24.08.2023 | Konut kredisi: konut sahibi tüketicilerde kredi/değer oranı | Konut Kredilerinde ve Konut Teminatlı Kredilerde Uygulanacak Kredi Değer Oranı ve Azami Kredi Tutarı Hk. Kurul Kararı | 1191 |
| `kurul_21.03.2024_10880.pdf` | 10880 | 21.03.2024 | Taşıt kredisi vade ve kredi/değer oranı (elektrikli taşıtlar) | Taşıt Kredilerine İlişkin Sınırların Değiştirilmesi Hk. Kurul Kararı | 1218 |
| `kurul_26.09.2024_10970.pdf` | 10970 | 26.09.2024 | Kredi kartı asgari ödeme | Kredi Kartı Asgari Ödeme Tutarının Değiştirilmesi Hk. Kurul Kararı | 1255 |
| `kurul_26.09.2024_10972.pdf` | 10972 | 26.09.2024 | Kredi kartı ve ihtiyaç kredisi yapılandırma | Kredi Kartı Borçlarının ve İhtiyaç Kredilerinin Yeniden Yapılandırılması Hk. Kurul Kararı | 1254 |
| `kurul_05.12.2024_11022.pdf` | 11022 | 05.12.2024 | Cep telefonu: tüketici kredisi vadesi | Cep Telefonu Alımlarında Kredi Vade Sınırlarında Değişiklik Yapılması Hk. Kurul Kararı | 1259 |
| `kurul_13.02.2025_11152.pdf` | 11152 | 13.02.2025 | Tüketici kredisi genel vade sınırı | Tüketici Kredileri Genel Vade Sınırının Değiştirilmesi Hk. Kurul Kararı | 1270 |
| `kurul_06.03.2025_11158.pdf` | 11158 | 06.03.2025 | Taşıt kredisi vade ve kredi/değer oranı (elektrikli taşıtlar) | Taşıt Kredilerine İlişkin Sınırların Değiştirilmesi Hk. Kurul Kararı | 1278 |
| `kurul_10.07.2025_11240.pdf` | 11240 | 10.07.2025 | Kredi kartı ve ihtiyaç kredisi yapılandırma | Kredi Kartı Borçlarının ve İhtiyaç Kredilerinin Yeniden Yapılandırılması Hk. Kurul Kararı | 1301 |
| `kurul_29.01.2026_11364.pdf` | 11364 | 29.01.2026 | Konut kredisi kredi/değer oranı | Konut Kredilerinde ve Konut Teminatlı Kredilerde Uygulanacak Kredi Değer Oranı ve Azami Kredi Tutarı Hk. Kurul Kararı | 1327 |
| `kurul_29.01.2026_11365.pdf` | 11365 | 29.01.2026 | KMH limiti | Kredili Mevduat Hesabı (KMH) Limitinin Belirlenmesi Hk. Kurul Kararı | 1324 |
| `kurul_29.01.2026_11366.pdf` | 11366 | 29.01.2026 | Kredi kartı ve ihtiyaç kredisi yapılandırma | Kredi Kartı Borçlarının ve İhtiyaç Kredilerinin Yeniden Yapılandırılması Hk. Kurul Kararı | 1325 |
| `kurul_29.01.2026_11367.pdf` | 11367 | 29.01.2026 | Kredi kartı limiti | Kredi Kartı Limitlerinin Belirlenmesi Hk. Kurul Kararı | 1326 |
| `kurul_01.10.2026_11581.pdf` | 11581 | 01.10.2026 | Kredi kartı asgari ödeme | Kredi Kartı Asgari Ödeme Tutarının Değiştirilmesi Hk. Kurul Kararı | 1349 |
| `kurul_01.10.2026_11582.pdf` | 11582 | 01.10.2026 | Cep telefonu: tüketici kredisi vadesi | Cep Telefonu Alımlarında Kredi Vade Sınırlarında Değişiklik Yapılması Hk. Kurul Kararı | 1348 |

## Known gaps

- **Credit card installment chain (2019–2020):** 9322 shortens some installment periods from values that do not appear in 8198, so at least one decision between them is missing. The corpus is at its 25-document limit, so we keep this as a known gap: no test questions whose answer depends on it, and it goes into the README limitations.
- **Referenced but not included:** 10525 (24.02.2023, housing loan-to-value, referenced by 10656), 9131 and 9811 (2020–2021, consumer loan maturity, referenced by 10222).

## Considered and excluded

- Two BDDK press releases (26.09.2024 and 30.01.2026): summaries, not binding text, and no `MADDE` structure.
- Finansal Sektöre Olan Borçların Yeniden Yapılandırılması Hakkında Yönetmelik: covers corporate debt restructuring via framework agreements, not retail banking.
