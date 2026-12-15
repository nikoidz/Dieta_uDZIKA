# Dieta Udzika

Specyfikacja funkcjonalna znajduje się w MASTERPROMPTtuim.docx. Kolejność prac i wyniki uruchomień zapisuj w IMPLEMENTATION_PLAN.md i IMPLEMENTATION_STATUS.md.

Najpierw implementuj pełny zakres wymagany przez specyfikację. Testy jednostkowe, integracyjne, mobilne i odbiorowe zaplanuj w osobnej fazie po implementacji. W statusie odróżniaj kod dodany od funkcji zweryfikowanej w działającym systemie.

Android jest natywnym klientem Kotlin/Compose. Interfejs jest polski. Źródłem cen, terminów i decyzji w finalnym systemie jest FastAPI z PostgreSQL. Dane demonstracyjne etapu ekranów muszą być oznaczone i oddzielone od finalnego klienta. Testy integracyjne bazy danych powinny używać PostgreSQL. Wdrożenie CI/CD dotyczy backendu. Używaj wyłącznie płatności sandbox. Sekrety poza repozytorium.
