# The house – made with Emkay Blocks (https://blocks.emkay.ai).
# The blocks are in blocks.json in the repository; open it in Emkay Blocks to change them.
from ovos_workshop.decorators import intent_handler
from ovos_workshop.skills import OVOSSkill


def _sound(skill, sound):
    """Play a sound from the little library, and wait while it sounds – on Emkay's synth (ovos-phal-plugin-midi)."""
    import time
    from ovos_bus_client.message import Message
    # (instrument, [(seconds after the start, note, length)])
    sounds = {
        "ding": (14, [(0, 84, 0.8)]),                                                  # tubular bell
        "fanfare": (56, [(0, 67, 0.15), (0.15, 72, 0.15), (0.3, 76, 0.15), (0.45, 79, 0.6)]),   # trumpet
        "oops": (57, [(0, 60, 0.25), (0.25, 56, 0.5)]),                                # trombone
        "level_up": (80, [(0, 72, 0.1), (0.1, 76, 0.1), (0.2, 79, 0.1), (0.3, 84, 0.3)]),     # square lead
        "magic": (8, [(0, 84, 0.1), (0.08, 88, 0.1), (0.16, 91, 0.1), (0.24, 96, 0.4)]),      # celesta
        "doorbell": (14, [(0, 76, 0.5), (0.5, 72, 0.8)]),
    }
    program, notes = sounds.get(sound, sounds["ding"])
    events = [["program", 0, 1, program]] + [["note", at, 1, note, 100, length] for at, note, length in notes]
    skill.bus.emit(Message("ovos.midi.events", {"source": skill.skill_id, "at": time.time() + 0.25, "events": events}))
    time.sleep(max(at + length for at, _, length in notes))


def _home_assistant(skill, sentence):
    """Home Assistant's answer to a sentence, as if someone said it to Assist – "" if none."""
    from ovos_bus_client.message import Message
    asked = Message("ovos.assist.process", {"utterance": sentence, "lang": skill.lang})
    answer = skill.bus.wait_for_response(asked, "ovos.assist.process.response", timeout=15)
    if answer is None:
        skill.log.warning("Home Assistant didn't answer – is it connected (Emkay: Where should Emkay think?)")
    return ((answer.data.get("speech") if answer else None) or "").strip()


def _from_the_web(skill, url, path):
    """One value from the JSON at url: path "a.b.0.c" walks into it ("" for all of it) – "" if it isn't there."""
    import requests
    try:
        data = requests.get(str(url), timeout=15).json()
    except Exception as e:
        skill.log.warning(f"From the web: {url}: {e}")
        return ""
    for part in [p for p in str(path).split(".") if p]:
        if isinstance(data, list):
            data = data[int(part)] if part.isdigit() and int(part) < len(data) else None
        elif isinstance(data, dict):
            data = data.get(part)
        else:
            data = None
        if data is None:
            skill.log.warning(f"From the web: no {path} in the answer from {url}")
            return ""
    return data


def _sensor(skill, sensor):
    """A reading of the device's own sensors (ovos.phal.sensor.get) – "" when there is none."""
    from ovos_bus_client.message import Message
    answer = skill.bus.wait_for_response(Message("ovos.phal.sensor.get", {"sensor_ids": [sensor]}),
                                         "ovos.phal.sensor.get.response", timeout=2)
    reading = (answer.data.get("sensors") or {}).get(sensor) if answer else None
    return reading["state"] if reading else ""


class TheHouseSkill(OVOSSkill):
    def initialize(self):
        # the skill's variables: there between sentences while the skill runs
        self.temp = None
        self.inside = None
        self.battery = None
        self.add_event("emkay.ha.doorbell", self._when_ha)   # Home Assistant: action ovos.send_message
        self.add_event("ovos.phal.sensor", self._when_sensor)   # the device's sensors (ovos-phal-plugin-browser)
        self.add_event("ovos.phal.binary_sensor", self._when_sensor)

    @intent_handler("good_night_house.intent")
    def handle_good_night_house(self, message):
        answer = _home_assistant(self, self.load_lang(lang=self.lang).render_dialog("home_assistant_1", None))
        if answer:
            self.speak(answer)
        self.speak_dialog("say_3")

    @intent_handler("how_warm_is_it_outside.intent")
    def handle_how_warm_is_it_outside(self, message):
        self.temp = _from_the_web(self, 'https://api.open-meteo.com/v1/forecast?latitude=55.68&longitude=12.57&current=temperature_2m', 'current.temperature_2m')
        self.speak_dialog("say_4", {"temp": self.temp})

    @intent_handler("how_warm_is_it_inside.intent")
    def handle_how_warm_is_it_inside(self, message):
        self.inside = _home_assistant(self, self.load_lang(lang=self.lang).render_dialog("home_assistant_2", None))
        if not len(self.inside):
            self.speak_dialog("say_5")
        else:
            self.speak_dialog("say_6", {"inside": self.inside})

    @intent_handler("how_is_your_battery.intent")
    def handle_how_is_your_battery(self, message):
        self.battery = _sensor(self, "battery_percent")
        self.speak_dialog("say_7", {"battery": self.battery})

    def _when_ha(self, message=None):
        _sound(self, "doorbell")
        self.speak_dialog("say_1")

    def _when_sensor(self, message=None):
        if not message or message.data.get("sensor_id") != "battery_charging":
            return
        if ((message.data if message else {}).get("state") or ""):
            self.speak_dialog("say_2")
