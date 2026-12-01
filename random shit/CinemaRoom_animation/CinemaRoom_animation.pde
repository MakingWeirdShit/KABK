PFont pilowlava, apfel, picnic, trickster, basteleurBold, tiny5;
ArrayList <PFont> animationFonts = new ArrayList<PFont>();
String textOnScreen;
int fontCounter;

void setup() {
  fullScreen();
  //fonts: Pilowlava, ApfelGrotezk-Regular, Picnic, Trickster, Basteleur-bold, Tiny5
  pilowlava = createFont("Pilowlava-Regular.otf", 178);
  apfel = createFont("ApfelGrotezk-Regular.otf", 178);
  picnic = createFont("PicNic-Regular.otf", 178);
  trickster = createFont("Trickster-Reg.otf", 178);
  basteleurBold = createFont("Basteleur-Bold.otf", 178);
  tiny5 = createFont("Tiny5-SemiBoldItalic.ttf", 178);

  animationFonts.add(pilowlava);
  animationFonts.add(apfel);
  animationFonts.add(picnic);
  animationFonts.add(trickster);
  animationFonts.add(basteleurBold);
  animationFonts.add(tiny5);
  textOnScreen = "Cinema Room";
  fontCounter = 0;
  frameRate(25);
}


void draw() {
  background(0);
  textAlign(CENTER, CENTER);
  int framesPerFont = 8;
  int fontStep = (frameCount - 1) / framesPerFont;
  float time = frameCount * 0.025f;
  int fontCount = animationFonts.size();

  for (int i = 0; i < textOnScreen.length(); i++) {
    char letter = textOnScreen.charAt(i);
    float x = 300 + 120 * i;
    float y = height / 2.0f;

    float n = noise(i * 7.31f, time);
    float position = constrain(
      map(n, 0.30f, 0.70f, 0, fontCount - 1), 0, fontCount - 1
      );
    int baseFont = floor(position);

    // Blend only around the midpoint between two fonts.
    float blend = constrain(map(position - baseFont, 0.45f, 0.65f, 0, 1), 0, 1);
    if (letter == ' ') continue;
    for (int layer = 0; layer < 2; layer++) {
      textFont(animationFonts.get((i + baseFont + layer) % fontCount));
      float alpha = 255 * (layer == 0 ? 1 - blend : blend);
      fill(lerpColor(#4C2BFF, #00AC9C, noise(i * 3.17f, time, 19)), alpha);
      for (int k = 0; k < 8; k++) {
        text(letter, x + 3 * cos(k * QUARTER_PI), y + 3 * sin(k * QUARTER_PI));
      }
      fill(lerpColor(#FF397B, #FFD54A, noise(i * 3.17f, time)), alpha);
      text(letter, x, y);
    }
  }
}

PFont getFont() {
  PFont tempFont;
  tempFont = animationFonts.get(fontCounter);

  fontCounter++;
  if (fontCounter >=  animationFonts.size() - 1) {
    fontCounter = 0;
  }
  return tempFont;
}
