"use client";

import { FESTIVAL_JOKES } from "../../lib/jokes";
import { useRotating } from "../../lib/useRotating";

/** A gloomy-but-cheerful festival line under the heading, changing every 30 s. */
export default function FestivalPunchline() {
  const { text, visible } = useRotating(FESTIVAL_JOKES);
  return (
    // Fixed height, so the page doesn't jump when the line appears or changes.
    <p
      className={`min-h-[3em] sm:min-h-[1.5em] text-sm sm:text-base text-amber-200 italic transition-opacity duration-500 ${
        text && visible ? "opacity-100" : "opacity-0"
      }`}
    >
      {text ?? " "}
    </p>
  );
}
