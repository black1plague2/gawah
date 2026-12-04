"""Frozen WebSocket /ws/live?station=&lang= contract for L1 and L4.

Binary messages contain signed little-endian PCM16, mono: client audio is
16 kHz (20–40 ms per frame), server audio is 24 kHz. JSON messages use the
discriminated unions below. Photo.data is raw base64 JPEG without a data URL.
The server closes after an Error or after the client sends End.
"""
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, Field, RootModel

from .contracts import Flags, ParseResponse, Row, Text, WitnessResult

INPUT_SAMPLE_RATE = 16000
OUTPUT_SAMPLE_RATE = 24000


class ActivityStart(BaseModel):
    type: Literal["activity_start"] = "activity_start"


class ActivityEnd(BaseModel):
    type: Literal["activity_end"] = "activity_end"


class TextMessage(BaseModel):
    type: Literal["text"] = "text"
    text: Text


class Photo(BaseModel):
    type: Literal["photo"] = "photo"
    data: str = Field(min_length=1, max_length=7_000_000)
    mime_type: Literal["image/jpeg"] = "image/jpeg"


class Frame(BaseModel):
    """Ephemeral dial guidance, never witness evidence. VIDEO lane addition."""
    type: Literal["frame"] = "frame"
    jpeg_b64: str = Field(min_length=1, max_length=204800)


class End(BaseModel):
    type: Literal["end"] = "end"


class WitnessAttach(BaseModel):
    """Additive: tells this socket which HTTP-uploaded dial photo belongs to the next record."""
    type: Literal["witness"] = "witness"
    witness_id: str = Field(pattern=r"^[0-9a-f]{32}$")


class ClientMessage(RootModel[Annotated[Union[ActivityStart, ActivityEnd, TextMessage, Photo, Frame, End, WitnessAttach], Field(discriminator="type")]]):
    pass


class TranscriptIn(BaseModel):
    type: Literal["transcript_in"] = "transcript_in"
    text: str
    finished: bool = False


class TranscriptOut(BaseModel):
    type: Literal["transcript_out"] = "transcript_out"
    text: str
    finished: bool = False


class Draft(ParseResponse):
    type: Literal["draft"] = "draft"
    draft_id: str


class Saved(BaseModel):
    type: Literal["saved"] = "saved"
    row: Row


class Flag(BaseModel):
    type: Literal["flag"] = "flag"
    flags: Flags
    message: str


class Witness(BaseModel):
    type: Literal["witness"] = "witness"
    result: WitnessResult
    photo_url: str | None = None


class Interrupted(BaseModel):
    type: Literal["interrupted"] = "interrupted"


class Tool(BaseModel):
    type: Literal["tool"] = "tool"
    name: str
    result: dict[str, Any]


class Error(BaseModel):
    type: Literal["error"] = "error"
    error: str
    message: str


class ServerMessage(RootModel[Annotated[Union[TranscriptIn, TranscriptOut, Draft, Saved, Flag, Witness, Interrupted, Tool, Error], Field(discriminator="type")]]):
    pass
