/** @type {import('tailwindcss').Config} */
// Thème « admin » sobre : gris neutres + bleus du logo AeroNav (marine #0e3462, bleu #2c86c8).
// Les noms historiques sont conservés pour que toutes les pages suivent le thème sans réécriture :
//   sky  = 50–300 gris neutres (fonds, bordures), 400–900 bleus du logo (actif, liens, séries optimisées) ;
//   brand = bleus du logo pour les éléments principaux (boutons, navigation active) ;
//   navy = texte quasi noir (zinc) ; flame = orange réservé aux alertes et aux séries « référence ».
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"] },
      colors: {
        sky: { 50: "#f7f7f8", 100: "#ececef", 200: "#e1e1e6", 300: "#c8c8cf", 400: "#5fa8dc", 500: "#2c86c8", 600: "#1f6fad", 700: "#195a8e", 800: "#144770", 900: "#0e3462" },
        brand: { 50: "#eef5fb", 100: "#d9e9f6", 200: "#b5d4ee", 400: "#5fa8dc", 500: "#2c86c8", 600: "#1f6fad", 700: "#195a8e", 800: "#144770", 900: "#0e3462" },
        navy: { 700: "#3f3f46", 800: "#27272a", 900: "#18181b" },
        flame: { 400: "#fb923c", 500: "#f97316", 600: "#ea580c" },
      },
      boxShadow: {
        card: "0 1px 2px rgba(24, 24, 27, 0.04)",
        soft: "0 1px 2px rgba(24, 24, 27, 0.06)",
      },
    },
  },
  plugins: [],
};
