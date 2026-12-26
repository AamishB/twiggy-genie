// "Paneer Butter Masala (Large)" and "Paneer Butter Masala" share one image
const SIZE = /\s*\((Regular|Large|Special|Combo|Mini|Half|Full|Small)\)$/i;
const slug = (text) =>
  text
    .toLowerCase()
    .replace(/&/g, "and")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");

export const dishSrc = (name) =>
  `/art/dishes/dish-${slug(name.replace(SIZE, ""))}.webp`;
export const cuisineSrc = (cuisine) =>
  `/art/cuisines/cuisine-${slug(cuisine)}.webp`;
