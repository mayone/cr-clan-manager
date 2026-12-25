from __future__ import annotations

import datetime
from enum import IntEnum, auto
from typing import Any

import pygsheets
from tqdm import tqdm

import credentials
from constants import NAME_MAX_LENGTH, ROLE_VALUE
from crapi import crapi
from credentials import Secret
from exceptions import SheetError
from utils import alignment, datetime_wrapper

align = alignment.align


class Color:
    # In tuple (red, green, blue, alpha)
    white = (0, 0, 0, 0)
    grey = (0.7382812, 0.7382812, 0.7382812, 0)
    red = (1, 0, 0, 0)
    blue = (0, 1, 1, 0)
    orange = (0.9647059, 0.69803923, 0.41960785, 0)
    skin = (1, 0.8980392, 0.6, 0)
    pink = (0.95686275, 0.8, 0.8, 0)
    d_green = (0.5764706, 0.76862746, 0.49019608, 0)
    d_blue = (0.6431373, 0.7607843, 0.95686275, 0)


class RecordGenre(IntEnum):
    UNKNOWN = auto()
    WAR = auto()
    DONATE = auto()


# Note prefixes written on record-column headers. Shared by both readers and writers
# so the read/write prefixes can never drift apart.
WAR_NOTE_PREFIX = "結算日"
DONATE_NOTE_PREFIX = "統計日"
RECORD_NOTE_GENRES = {WAR_NOTE_PREFIX: RecordGenre.WAR, DONATE_NOTE_PREFIX: RecordGenre.DONATE}


class Sheet:
    def __init__(self, index: int = 0) -> None:
        self.__sheet = self.__open_sheet(index)
        self.__crapi = crapi.CRAPI()

    def __open_sheet(self, index: int) -> Any:
        """Open worksheet.

        Parameters
        ----------
        index : int
            Index of worksheet in spreadsheet (starts from 0).
        """
        key = credentials.load(Secret.GOOGLE_KEY)
        if key is None:
            return None

        try:
            client = pygsheets.authorize(service_account_json=key)
        except Exception:
            return None

        # Open a worksheet from spreadsheet
        try:
            spreadsheet = client.open("[皇室戰爭] 部落統計")
            sheet = spreadsheet.worksheet("index", index)
        except Exception:
            return None

        return sheet

    def __check_sheet(self) -> Any:
        if self.__sheet is not None:
            return self.__sheet
        if credentials.load(Secret.GOOGLE_KEY) is None:
            raise SheetError("No Google key. Run: python main.py secret set google-key <json file>")
        raise SheetError(
            "Cannot open the sheet. Check the network, and share the sheet with the account "
            "that `python main.py secret status` shows"
        )

    def __set_frozen_cols(self, num_cols: int) -> None:
        sheet = self.__check_sheet()
        sheet.frozen_cols = num_cols

    def __get_tag_cells(self) -> list[Any]:
        sheet = self.__check_sheet()
        tag_cell = sheet.find("標籤")[0]
        tag_cell.link(sheet)
        start = tag_cell.neighbour("bottom")
        end = start
        while end.neighbour("bottom").value != "":
            end = end.neighbour("bottom")

        tag_cells = [row[0] for row in sheet.range(start.label + ":" + end.label, returnas="cells")]

        return tag_cells

    def __ensure_empty_last_col(self, col_offset: int) -> int:
        """Insert a column before the last one when it is occupied, keeping the last column empty.

        Parameters
        ----------
        col_offset : int
            Offset of the latest record column from the last column.

        Returns
        -------
        col_offset : int
            Updated offset after the potential insertion.
        """
        sheet = self.__check_sheet()
        if col_offset <= 1:
            sheet.insert_cols(sheet.cols - 1, number=1, values=None, inherit=False)
            col_offset += 1
        return col_offset

    def __sort_by_trophies(self, last_updated_row_index: int = 51) -> None:
        sheet = self.__check_sheet()

        print("Sorting by trophies...")
        # basecolumnindex starts from 0
        sheet.sort_range(
            start=(2, 1),
            end=(last_updated_row_index, sheet.cols),
            basecolumnindex=sheet.find("最高盃數")[0].col - 1,
            sortorder="DESCENDING",
        )

        print("Sorted by trophies")

    def init(self) -> None:
        sheet = self.__check_sheet()
        header_cells = sheet.get_row(1, returnas="cells")

        # Setup headers
        for header_cell in header_cells:
            header_cell.color = Color.grey
        header_cells[0].value = "帳號"
        header_cells[1].value = "標籤"
        header_cells[2].value = "最高盃數"
        header_cells[3].value = "職位"
        header_cells[3].note = "首領 3\n副首 2\n長老 1\n成員 0"
        sheet.adjust_column_width(start=0, pixel_size=120)
        sheet.adjust_column_width(start=2, pixel_size=60)
        sheet.adjust_column_width(start=3, pixel_size=60)
        self.__set_frozen_cols(4)

        # Add members
        self.update_members()

    def update_members(self) -> None:
        sheet = self.__check_sheet()
        tag_cells = self.__get_tag_cells()
        members = self.__crapi.get_members_dic()

        if not members:
            print("Error: Failed to retrieve members. 'members' is None.")
            return

        sheet_tags = set()
        insertable_row_index = tag_cells[-1].row + 1
        last_inserted_row_index = 0

        # Put none exist members in list
        member_to_remove = []
        for tag_cell in tag_cells:
            tag = tag_cell.value
            if tag not in members:
                name = tag_cell.neighbour("left").value
                member_to_remove.append((name, tag_cell.row))
                continue
            sheet_tags.add(tag)

        # Remove none exist members in reversed order
        for name, row_index in reversed(member_to_remove):
            # Insert empty row in the bottom
            sheet.insert_rows(tag_cells[-1].row)
            sheet.delete_rows(row_index)
            print(f"Member: {align(name, length=NAME_MAX_LENGTH)} is removed")
            insertable_row_index -= 1

        # Add new members
        for tag, member in members.items():
            if tag not in sheet_tags:
                row_to_fill = sheet.get_row(insertable_row_index, returnas="cells")
                row_to_fill[0].value = member["name"]
                row_to_fill[1].value = tag
                row_to_fill[2].value = member["bestTrophies"]
                role = member["role"]
                value, color_name = ROLE_VALUE.get(role, ("0", None))
                row_to_fill[3].value = value
                if color_name:
                    row_to_fill[3].color = getattr(Color, color_name)
                print(f"Member: {align(member['name'], length=NAME_MAX_LENGTH)} is added")
                last_inserted_row_index = insertable_row_index
                insertable_row_index += 1

        if last_inserted_row_index > 0:
            self.__sort_by_trophies(last_inserted_row_index)

    def update_trophies(self) -> None:
        tag_cells = self.__get_tag_cells()
        members = self.__crapi.get_members_dic()
        last_updated_row_index = 0

        if not members:
            print("Error: Failed to retrieve members. 'members' is None.")
            return

        print("Updating trophies...")

        for tag_cell in tag_cells:
            tag = tag_cell.value
            try:
                member = members[tag]
            except KeyError:
                print(f"Warning: member tag {tag} does not exist")
                continue
            trophy_cell = tag_cell.neighbour("right")
            if int(trophy_cell.value) < int(member["bestTrophies"]):
                name = align(member["name"], length=NAME_MAX_LENGTH)
                old = trophy_cell.value
                new = member["bestTrophies"]
                print(f"Update member {name} trophies: {old} -> {new}")
                trophy_cell.value = str(member["bestTrophies"])
                last_updated_row_index = trophy_cell.row

        if last_updated_row_index > 0:
            self.__sort_by_trophies(last_updated_row_index)
            print("Trophies updated")
        else:
            print("Trophies are already up to date")

    @staticmethod
    def _find_latest_record(
        header_cells: list[Any], genre_keywords: dict[str, RecordGenre], total_cols: int
    ) -> tuple[RecordGenre, str | None, int]:
        """Scan header cells from right to find the latest record metadata.

        Parameters
        ----------
        header_cells : list
            Row 1 cells from the sheet.
        genre_keywords : dict
            Mapping of note prefix -> RecordGenre, e.g. RECORD_NOTE_GENRES.
        total_cols : int
            Total column count of the sheet, used to compute the column offset.

        Returns
        -------
        (genre, date, col_offset) : tuple
        """
        for header_cell in reversed(header_cells):
            if header_cell.note is not None:
                try:
                    parts = header_cell.note.split()
                    genre = genre_keywords.get(parts[0], RecordGenre.UNKNOWN)
                    if genre != RecordGenre.UNKNOWN:
                        return genre, parts[1], total_cols - header_cell.col
                except (IndexError, AttributeError):
                    continue
        return RecordGenre.UNKNOWN, None, 0

    @staticmethod
    def _record_columns(header_cells: list[Any]) -> list[tuple[int, RecordGenre, str]]:
        """Extract dated war/donation columns from the header row.

        Returns
        -------
        list of (col_index, genre, date) in left-to-right column order, one entry per
        column whose note marks a war ("結算日") or donation ("統計日") record.
        """
        columns = []
        for cell in header_cells:
            note = cell.note
            if not note:
                continue
            parts = note.split()
            genre = RECORD_NOTE_GENRES.get(parts[0]) if parts else None
            if genre is None:
                continue
            try:
                columns.append((cell.col, genre, parts[1]))
            except IndexError:
                continue
        return columns

    @staticmethod
    def _latest_war_date(record_columns: list[tuple[int, RecordGenre, str]]) -> str:
        """Date of the right-most war record, or "00000000" when none exists.

        Donations are intentionally ignored so a recent donation cannot block the
        back-fill of older, still-unrecorded wars.
        """
        latest = "00000000"
        for _col, genre, date in record_columns:
            if genre == RecordGenre.WAR:
                latest = date
        return latest

    @staticmethod
    def _leading_unrecorded(dates: list[str], latest_war_date: str) -> int:
        """Count the leading races (racelog is newest-first) that are newer than the
        latest recorded war, i.e. the wars not yet written to the sheet."""
        count = 0
        for date in dates:
            if date > latest_war_date:
                count += 1
            else:
                break
        return count

    @staticmethod
    def _insert_col_for_date(
        record_columns: list[tuple[int, RecordGenre, str]], date: str, append_col: int
    ) -> int:
        """Column index at which to insert a war column dated `date` so columns stay
        ordered by date (the existing column at that index shifts right). Returns
        `append_col` when `date` is newer than every existing record."""
        for col, _genre, col_date in record_columns:
            if col_date > date:
                return col
        return append_col

    def update_racelog(self) -> bool | None:
        sheet = self.__check_sheet()
        racelog = self.__crapi.get_racelog()

        if not racelog:
            print("Error: Failed to retrieve racelog. 'racelog' is None.")
            return

        header_cells = sheet.get_row(1, returnas="cells")
        latest_war_date = self._latest_war_date(self._record_columns(header_cells))
        dates = [datetime_wrapper.utc_str_to_local_date_str(r["createdDate"]) for r in racelog]
        unrecorded = self._leading_unrecorded(dates, latest_war_date)

        # Fill oldest-first so each missing war lands in its own chronological column.
        for race in reversed(racelog[:unrecorded]):
            col_index = self.__insert_race_column(race)
            self.__fill_race(col_index, race)

        return True

    def __insert_race_column(self, race: dict[str, Any]) -> int:
        """Insert an empty column at the chronological position for `race` and return
        its index, keeping the last column empty."""
        sheet = self.__check_sheet()
        race_date = datetime_wrapper.utc_str_to_local_date_str(race["createdDate"])
        record_columns = self._record_columns(sheet.get_row(1, returnas="cells"))
        # Append after the right-most record, or at the first data column on a fresh sheet.
        append_col = record_columns[-1][0] + 1 if record_columns else 5
        target_col = self._insert_col_for_date(record_columns, race_date, append_col)
        sheet.insert_cols(target_col - 1, number=1, values=None, inherit=False)
        return target_col

    def __fill_race(self, col_index: int, race: dict[str, Any]) -> None:
        """Fill the given race's records into the target column.

        Parameters
        ----------
        col_index : int
            1-based index of the target column.
        race: Object
            The race from the racelog to be recorded
        """
        sheet = self.__check_sheet()
        tag_cells = self.__get_tag_cells()

        # Get info from race
        race_end_date = datetime_wrapper.utc_str_to_local_date_str(race["createdDate"])
        standings = race["standings"]
        participants = None
        for standing in standings:
            clan = standing["clan"]
            if clan["tag"] == self.__crapi.get_clan_tag():
                participants = clan["participants"]
                participants.sort(key=lambda p: p["fame"], reverse=True)
                break

        print("Filling race " + race_end_date)

        season_id = race["seasonId"]
        section_idx = race["sectionIndex"]
        week_idx = section_idx + 1

        header_cell = sheet.cell((1, col_index))
        header_cell.value = f"部落戰 {season_id}-{week_idx}"
        header_cell.note = f"{WAR_NOTE_PREFIX} {race_end_date}"
        header_cell.color = Color.pink

        if not participants:
            return

        # Fill race records into sheet
        tag_to_row = {tag_cell.value: tag_cell.row for tag_cell in tag_cells}
        for i, p in enumerate(tqdm(participants)):
            tag = p["tag"]
            row_index = tag_to_row.get(tag)
            if row_index is None:
                print(f"Warning: member tag {tag} does not exist")
                continue
            cell = sheet.cell((row_index, col_index))

            fame = p["fame"]
            decks = p["decksUsed"]

            # Form record and fill in
            record = f"{str(fame)} ({str(decks)})"
            cell.value = record

            # Mark inactive members (didn't participate in war day)
            if fame == 0:
                cell.color = Color.red
                cell.note = "未參加"

            # Mark top 5 participants
            if i < 5:
                cell.color = Color.blue
                cell.note = f"ranking: {i + 1}"

    def update_donations(self, date: str | None = None) -> None:
        sheet = self.__check_sheet()
        tag_cells = self.__get_tag_cells()
        members = self.__crapi.get_members_dic()

        if not members:
            print("Error: Failed to retrieve members. 'members' is None.")
            return

        header_cells = sheet.get_row(1, returnas="cells")

        latest_updated_genre, latest_updated_date, latest_updated_col_offset = (
            self._find_latest_record(header_cells, RECORD_NOTE_GENRES, sheet.cols)
        )

        now = datetime_wrapper.get_now()
        if date:
            record_dt = datetime.datetime(
                now.year, int(date.split("/")[0]), int(date.split("/")[1])
            )
            full_date = datetime_wrapper.get_date_str(record_dt)
        else:
            date = now.strftime("%m/%d")
            full_date = datetime_wrapper.get_date_str(now)

        if latest_updated_date == full_date and latest_updated_genre == RecordGenre.DONATE:
            # Update the existed record
            col_index = sheet.cols - latest_updated_col_offset
        else:
            latest_updated_col_offset = self.__ensure_empty_last_col(latest_updated_col_offset)
            # Record in new column
            col_offset = latest_updated_col_offset - 1
            col_index = sheet.cols - col_offset

        header_cell = sheet.cell((1, col_index))
        header_cell.value = "捐贈 " + date
        header_cell.note = f"{DONATE_NOTE_PREFIX} {full_date}"
        header_cell.color = Color.skin

        print(f"Updating donations {date}")

        # Update donations of each member
        for tag_cell in tqdm(tag_cells):
            tag = tag_cell.value
            try:
                member = members[tag]
            except KeyError:
                print(f"Warning: member tag {tag} does not exist")
                continue

            row_index = tag_cell.row

            cell = sheet.cell((row_index, col_index))
            cell.value = str(member["donations"])
