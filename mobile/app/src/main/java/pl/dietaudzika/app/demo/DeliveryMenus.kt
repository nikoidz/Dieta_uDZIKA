package pl.dietaudzika.app.demo

// Dane przykładowych porcji w wariancie 2000 kcal. Kolejność odpowiada kategoriom w katalogu.
internal data class Portion(val grams: Int, val protein: Int, val fat: Int, val carbs: Int, val ingredients: String, val allergens: String) {
    val kcal get() = 4 * protein + 9 * fat + 4 * carbs
}

internal val deliveryMenus = mapOf(
    "forest" to listOf(
        Portion(310, 24, 20, 56, "Jaja, rydze, chleb żytni, masło, szczypiorek", "Jaja, mleko, gluten (żyto)"),
        Portion(220, 18, 8, 14, "Skyr, jeżyny, orzechy włoskie", "Mleko, orzechy włoskie"),
        Portion(510, 47, 24, 74, "Dziczyzna, kasza gryczana, podgrzybki, marchew, cebula, olej rzepakowy", "Brak w przykładowym składzie"),
        Portion(150, 10, 8, 22, "Mąka pszenna, twaróg, mleko, jajo, jagody", "Gluten (pszenica), mleko, jaja"),
        Portion(330, 29, 16, 35, "Pieczony jeleń, sałata, pieczone ziemniaki, żurawina, oliwa", "Brak w przykładowym składzie"),
    ),
    "classic" to listOf(
        Portion(340, 17, 16, 72, "Płatki owsiane, mleko, jagody, pestki dyni", "Owies, mleko"),
        Portion(130, 10, 8, 22, "Chleb żytni, jajo, jogurt, szczypiorek", "Żyto, jaja, mleko"),
        Portion(510, 45, 20, 85, "Indyk, kasza gryczana, marchew, brokuł, oliwa", "Brak w przykładowym składzie"),
        Portion(235, 10, 4, 31, "Jogurt naturalny, maliny, płatki owsiane", "Mleko, owies"),
        Portion(370, 30, 16, 34, "Kurczak, sałata, pieczone ziemniaki, pomidor, oliwa", "Brak w przykładowym składzie"),
    ),
    "strong" to listOf(
        Portion(300, 40, 20, 40, "Jaja, twaróg, płatki owsiane, maliny", "Jaja, mleko, owies"),
        Portion(235, 23, 4, 18, "Skyr, jagody, migdały", "Mleko, migdały"),
        Portion(510, 56, 16, 83, "Indyk, ryż, brokuł, oliwa", "Brak w przykładowym składzie"),
        Portion(180, 21, 4, 20, "Twaróg, mąka pszenna, jajo, mleko", "Mleko, pszenica, jaja"),
        Portion(330, 39, 16, 25, "Jaja, kurczak, ziemniak, szpinak, oliwa", "Jaja"),
    ),
    "veggie" to listOf(
        Portion(320, 23, 20, 57, "Jaja, kurki, chleb żytni, masło", "Jaja, żyto, mleko"),
        Portion(240, 10, 4, 31, "Jogurt, banan, jagody, migdały", "Mleko, migdały"),
        Portion(490, 22, 24, 99, "Ryż, borowiki, ser z podpuszczką mikrobiologiczną, bulion warzywny, oliwa", "Mleko"),
        Portion(160, 14, 8, 18, "Twaróg, jajo, mleko, mąka pszenna", "Mleko, jaja, pszenica"),
        Portion(325, 19, 20, 36, "Halloumi z podpuszczką mikrobiologiczną, pomidor, ogórek, kasza bulgur", "Mleko, pszenica"),
    ),
    "fish" to listOf(
        Portion(320, 24, 24, 47, "Jaja, awokado, chleb żytni, pomidor", "Jaja, żyto"),
        Portion(145, 17, 8, 15, "Tuńczyk, jogurt, chleb żytni, koper", "Ryby, mleko, żyto"),
        Portion(495, 43, 28, 69, "Łosoś, brokuł, ryż, oliwa, cytryna", "Ryby"),
        Portion(230, 9, 4, 32, "Jogurt, jabłko, porzeczki, płatki owsiane", "Mleko, owies"),
        Portion(330, 31, 16, 33, "Krewetki, sałata, ziemniaki, oliwa", "Skorupiaki"),
    ),
    "vegan" to listOf(
        Portion(315, 23, 20, 57, "Tofu, pieczarki, chleb żytni, olej rzepakowy", "Soja, żyto"),
        Portion(215, 6, 4, 35, "Płatki owsiane, napój owsiany, gruszka", "Owies"),
        Portion(500, 25, 20, 105, "Ciecierzyca, ryż, dynia, pomidor, mleczko kokosowe", "Brak w przykładowym składzie"),
        Portion(160, 6, 8, 26, "Chia, napój sojowy, jagody, banan", "Soja"),
        Portion(325, 20, 16, 44, "Tofu, komosa, pomidory, sałata, oliwa", "Soja"),
    ),
    "med" to listOf(
        Portion(290, 20, 16, 69, "Jogurt grecki, morele, płatki owsiane, migdały", "Mleko, owies, migdały"),
        Portion(135, 6, 8, 26, "Chleb pszenny, pomidor, oliwa, bazylia", "Pszenica"),
        Portion(490, 44, 24, 77, "Dorsz, ziemniaki, oliwki, pomidory, oliwa", "Ryby"),
        Portion(165, 5, 12, 18, "Winogrona, orzechy włoskie", "Orzechy włoskie"),
        Portion(325, 18, 20, 37, "Ser feta, pomidor, ogórek, oliwki, pieczywo pszenne", "Mleko, pszenica"),
    ),
    "keto" to listOf(
        Portion(270, 26, 40, 9, "Jaja, awokado, oliwa, pomidor", "Jaja"),
        Portion(115, 18, 12, 5, "Łosoś, serek śmietankowy, ogórek", "Ryby, mleko"),
        Portion(440, 45, 56, 4, "Wołowina, kalafior, masło, oliwa", "Mleko"),
        Portion(115, 2, 20, 3, "Kokos, śmietanka kokosowa, kakao", "Brak w przykładowym składzie"),
        Portion(290, 20, 32, 8, "Ser dojrzewający, oliwki, sałata, olej rzepakowy", "Mleko"),
    ),
)
