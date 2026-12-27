// Earshot voice loop: the part of Plate that could become an SDK other apps install.
// Rule for this folder: it must never import anything from Plate (../lib, ../screens…).
// An app provides two functions (start, turn) that call ITS server; this folder does the voice.

export { startConversation, type ConversationOptions, type Heard, type Reply, type State } from "./loop";
export { HearingError, hearWithPhone, phoneCanHear } from "./recognize";
export { listenOnce, openMic, type ListenOptions } from "./listen";
export { AutoplayBlocked, playReply } from "./play";
export { toWav16k } from "./wav";
