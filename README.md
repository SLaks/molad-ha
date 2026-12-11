# Molad Sensor

<img src="custom_components/molad/brand/icon.png" alt="Molad Sensor Icon" width="128" />

[![hacs_badge](https://img.shields.io/badge/HACS-Default-41BDF5.svg?style=for-the-badge)](https://github.com/hacs/integration)


Molad Sensor for [HACS](https://github.com/hacs/integration)

## Installation
### Download
Use [HACS](https://github.com/hacs/integration) or download the molad directory from inside the apps directory here to your local apps directory

### Integration Setup
- Browse to your Home Assistant instance.
- In the sidebar click on Configuration.
- From the configuration menu select: Integrations.
- In the bottom right, click on the Add Integration button.
- From the list, search and select "Molad".
- Follow the instruction on screen to complete the set up.
- After completing, the Molad sensors will be immediately available for use.

## Usage
The timezone and location are fetched from your Home Assistant configuration.
This app adds three sensors and a binary sensor exposing Molad and Kiddush Levana details for the upcoming Jewish Month:

1. `sensor.molad` with the upcoming Molad as the value and more detailed properties as attributes:

| Attribute      | Description | Example |
| ----------- | ----------- | --- |
| day | Day of the week of the next Molad occurence | Sunday |
| hours | Hour of the next Molad occurence | 3 |
| minutes | Minutes of the next Molad occurence | 36 |
| am_or_pm | AM/PM of the next Molad occurence | pm |
| chalakim | Chalakim of the next Molad occurence | 15 |
| friendly | Human readable text of the next Molad occurence | Sunday, 3:36 pm and 15 chalakim |
| timestamp | Full ISO 8601 timestamp of the next Molad occurrence | 2024-04-08T23:36:26.837333+03:00 |
| rosh_chodesh | Days of the week of next Rosh Chodesh | Monday & Tuesday |
| rosh_chodesh_days | List of days of the week of next Rosh Chodesh | Monday, Tuesday |
| rosh_chodesh_dates | List of dates of next Rosh Chodesh | 2024-12-31, 2025-01-01 |
| is_shabbos_mevorchim |  `true` if today is Shabbos Mevorchim, `false` if not | false |
| is_upcoming_shabbos_mevorchim |  `true` if the upcoming Shabbos is Shabbos Mevorchim, `false` if not | false |
| month_name | Month name of next Rosh Chodesh | Tammuz |

2. `sensor.is_shabbos_mevorchim` - `true` if today is Shabbos Mevorchim, `false` if not

3. `sensor.is_upcoming_shabbos_mevorchim` - `true` if the upcoming Shabbos is Shabbos Mevorchim, `false` if not (known limitation: this sensor works purely on secular days of the week and will count the upcoming Shabbos from Sunday and not Motzei Shabbos)

4. `binary_sensor.can_say_kiddush_levana` - `on` when the current time is between the earliest (Molad + 72 hours) and latest (Molad + 14 days, 18 hours, 22 minutes) Kiddush Levana times, `off` otherwise, with attributes for the active or next upcoming cycle:

| Attribute | Description | Example |
| ----------- | ----------- | --- |
| earliest | ISO 8601 timestamp of the earliest Kiddush Levana time (Molad + 72 hours) | 2024-04-11T23:36:26.837333+03:00 |
| latest | ISO 8601 timestamp of the latest Kiddush Levana time (Molad + 14 days, 18 hours, 22 minutes) | 2024-04-23T17:58:28.504000+03:00 |
| month_name | Hebrew month name of the active or upcoming Kiddush Levana cycle | Nissan |

## Usage Tips

- Use [Lunar Tracker](http://lunar-tracker.slaks.net/) to add a conditional card showing where the moon is.
- Use the following template sensor to indicate when to *actually* say Kiddush Levana, based on the [Jewish Calendar](https://www.home-assistant.io/integrations/jewish_calendar/) integration (you may need to change some of its entity IDs, depending on when you set up the integration):

```yaml
template:
  - binary_sensor:
      - name: "Can Actually Say Kiddush Levana"
        unique_id: can_actually_say_kiddush_levana
        icon: mdi:moon-waxing-crescent
        availability: >
          {{ has_value('binary_sensor.can_say_kiddush_levana')
             and has_value('sensor.jewish_calendar_t_set_hakochavim')
             and has_value('sensor.jewish_calendar_alot_hashachar')
             and has_value('sensor.jewish_calendar_date') }}
        state: >
          {% set base_ok = is_state('binary_sensor.can_say_kiddush_levana', 'on') %}

          {# Nighttime: after Tzeit HaKochavim or before Alot HaShachar #}
          {% set tset = states('sensor.jewish_calendar_t_set_hakochavim') | as_datetime %}
          {% set alot = states('sensor.jewish_calendar_alot_hashachar') | as_datetime %}
          {% set is_night = now() >= tset or now() < alot %}

          {# Exclude Shabbat & Yom Tov (including Yom Kippur until Havdalah) #}
          {% set not_issur_melacha = is_state('binary_sensor.jewish_calendar_issur_melacha_in_effect', 'off') %}

          {# Hebrew month & day attributes from Jewish Calendar #}
          {% set month = state_attr('sensor.jewish_calendar_date', 'hebrew_month') | default('') %}
          {% set day = state_attr('sensor.jewish_calendar_date', 'hebrew_day') | int(0) %}

          {# Wait until after Tisha B'Av (Av 1-9) and after Yom Kippur (Tishrei 1-10) #}
          {% set before_tisha_bav = month in ['Av', 'אב'] and (day < 9 or (day == 9 and now() < tset)) %}
          {% set before_yom_kippur = month in ['Tishrei', 'תשרי'] and (day < 10 or (day == 10 and now() < tset)) %}

          {{ base_ok and is_night and not_issur_melacha and not before_tisha_bav and not before_yom_kippur }}
```

## License

This repository is licensed under the [MIT License](LICENSE). Note that this project is derived from original code ([chaimchaikin/molad-hacs](https://github.com/chaimchaikin/molad-hacs)) which has no explicit license; the MIT License applies to the modifications and additions made in this repository.