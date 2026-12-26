/*
 * The app's name, drawn as shapes so it looks the same whether or not a font has loaded.
 * Wide bold capitals based on Mona Sans Expanded (SIL Open Font License), with both E's cut at a slant so the
 * base is the longest arm. Takes the color of the text around it; set the height in CSS.
 */

export const APP_NAME = "Gressen";

const G = "M386 -10Q303 -10 235 17Q167 43 119 91Q70 139 43 206Q17 273 17 354Q17 445 46 516Q76 587 131 637Q187 686 265 712Q343 738 440 738Q546 738 629 707Q713 675 764 618Q815 561 824 483H630Q623 514 597 539Q571 563 532 577Q492 590 441 590Q364 590 312 561Q260 532 235 480Q209 428 209 359Q209 306 225 264Q241 223 270 194Q299 166 340 151Q381 136 431 136Q487 136 534 154Q580 172 608 203Q636 235 636 276V307L662 277H424V403H833V0H682L674 112H667Q647 74 605 47Q563 19 507 5Q450 -10 386 -10Z";
const R = "M52 0V729H510Q564 729 605 720Q647 711 678 693Q708 675 728 650Q748 625 758 593Q767 562 767 524Q767 453 731 407Q694 360 634 343V336Q671 330 697 313Q722 296 736 269Q749 241 749 201V75Q749 54 750 37Q752 20 757 0H564Q559 16 558 35Q558 53 558 74V171Q558 204 548 224Q538 244 516 253Q493 262 452 262H228V398H448Q520 398 547 425Q574 452 574 495Q574 520 565 538Q556 555 539 566Q523 576 499 580Q476 585 448 585H243V0Z";
const E = "M52 0L732 0L684 151L202 151L202 297L637 297L592 438L202 438L202 578L547 578L499 729L52 729Z";
const S = "M371 -10Q249 -10 170 22Q91 53 53 107Q14 162 13 233H212Q214 199 232 173Q251 148 287 135Q324 121 378 121Q425 121 457 131Q489 140 505 159Q522 178 522 204Q522 228 513 243Q503 258 483 266Q462 275 430 280Q397 286 349 291Q270 301 210 316Q151 331 111 356Q72 381 52 418Q32 456 32 509Q32 583 72 634Q113 684 188 711Q263 738 367 738Q462 738 533 712Q604 687 645 637Q686 588 692 517H499Q496 550 478 570Q459 590 429 599Q399 609 359 609Q318 609 288 599Q258 590 243 573Q228 555 228 531Q228 503 243 488Q258 473 296 465Q333 457 400 449Q482 440 542 425Q602 411 641 385Q680 360 699 320Q719 280 719 219Q719 148 678 96Q638 45 561 18Q484 -10 371 -10Z";
const N = "M52 0V729H283L623 248H630L625 464V729H814V0H586L247 476H238L244 268V0Z";

/** Each letter and where it starts. The spacing was set by eye, so it isn't even steps. */
const LETTERS: [string, number][] = [[G, 0], [R, 929], [E, 1784], [S, 2554], [S, 3348], [E, 4142], [N, 4909]];

export function Wordmark({ className = "", decorative = false }: { className?: string; decorative?: boolean }) {
  return (
    <svg className={`wordmark ${className}`.trim()} viewBox="16 -740 5707 752" fill="currentColor"
      {...(decorative ? { "aria-hidden": true } : { role: "img", "aria-label": APP_NAME })}>
      <g transform="scale(1 -1)">
        {LETTERS.map(([d, x]) => <path key={x} transform={`translate(${x})`} d={d} />)}
      </g>
    </svg>
  );
}

/** The small mark a founding team carries on its own pages. */
export function FoundingToken({ until }: { until?: string }) {
  return (
    <span className="founding-token" title={until && `Free until ${until}`}>
      <span className="founding-mark" aria-hidden><svg viewBox="16 -740 818 752" fill="currentColor"><path transform="scale(1 -1)" d={G} /></svg></span>
      Founding Team
    </span>
  );
}

/** Just the G, where the whole name doesn't fit. */
export function LetterMark({ className = "" }: { className?: string }) {
  return (
    <svg className={`lettermark ${className}`.trim()} viewBox="16 -740 818 752" fill="currentColor" role="img" aria-label={APP_NAME}>
      <path transform="scale(1 -1)" d={G} />
    </svg>
  );
}
