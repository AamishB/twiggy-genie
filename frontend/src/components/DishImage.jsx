import { useState } from "react";
import { cuisineSrc, dishSrc } from "../art";

/** A dish photo, falling back to the restaurant's cuisine scene if the dish has no image. */
export default function DishImage({ name, cuisine }) {
  const [src, setSrc] = useState(dishSrc(name));
  const fallback = cuisineSrc(cuisine);
  return (
    <img
      className="dish-img"
      src={src}
      alt=""
      onError={() => src !== fallback && setSrc(fallback)}
    />
  );
}
