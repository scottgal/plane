.method public hidebysig static
uint8[] Read (
class [System.Runtime]System.IO.Stream input,
string expected
) cil managed
{
.custom instance void [System.Runtime]System.Runtime.CompilerServices.NullableContextAttribute::.ctor(uint8) = (
01 00 01 00 00
)
.param [0]
.custom instance void [System.Runtime]System.Runtime.CompilerServices.NullableAttribute::.ctor(uint8) = (
01 00 02 00 00
)
.maxstack 4
.locals init (
[0] class [System.Security.Cryptography]System.Security.Cryptography.IncrementalHash,
[1] uint8[],
[2] uint8[],
[3] int32,
[4] int32,
[5] string,
[6] int32,
[7] int32,
[8] int32,
[9] uint8[],
[10] valuetype [System.Runtime]System.Span`1<uint8>
)
IL_0000: call valuetype [System.Security.Cryptography]System.Security.Cryptography.HashAlgorithmName [System.Security.Cryptography]System.Security.Cryptography.HashAlgorithmName::get_SHA256()
IL_0005: call class [System.Security.Cryptography]System.Security.Cryptography.IncrementalHash [System.Security.Cryptography]System.Security.Cryptography.IncrementalHash::CreateHash(valuetype [System.Security.Cryptography]System.Security.Cryptography.HashAlgorithmName)
IL_000a: stloc.0
.try
{
IL_000b: ldc.i4 4096
IL_0010: newarr [System.Runtime]System.Byte
IL_0015: stloc.1
IL_0016: ldc.i4.8
IL_0017: newarr [System.Runtime]System.Byte
IL_001c: stloc.2
IL_001d: ldc.i4.0
IL_001e: stloc.3
IL_001f: ldc.i4.0
IL_0020: stloc.s 4
IL_0022: ldarg.0
IL_0023: ldloc.1
IL_0024: ldc.i4.0
IL_0025: ldloc.1
IL_0026: ldlen
IL_0027: conv.i4
IL_0028: callvirt instance int32 [System.Runtime]System.IO.Stream::Read(uint8[], int32, int32)
IL_002d: stloc.s 6
IL_002f: ldloc.s 6
IL_0031: brfalse.s IL_00a7
IL_0033: ldloc.s 6
IL_0035: ldc.i4 10485760
IL_003a: ldloc.3
IL_003b: sub
IL_003c: ble.s IL_0046
IL_003e: ldnull
IL_003f: stloc.s 9
IL_0041: leave IL_00d8
IL_0046: ldloc.0
IL_0047: ldloc.1
IL_0048: ldc.i4.0
IL_0049: ldloc.s 6
IL_004b: callvirt instance void [System.Security.Cryptography]System.Security.Cryptography.IncrementalHash::AppendData(uint8[], int32, int32)
IL_0050: ldloc.3
IL_0051: call int32 Reader::First(int32)
IL_0056: stloc.s 7
IL_0058: ldloc.3
IL_0059: ldloc.s 6
IL_005b: call int32 Reader::Last(int32, int32)
IL_0060: stloc.s 8
IL_0062: ldloc.s 7
IL_0064: ldloc.s 8
IL_0066: bge.s IL_009d
IL_0068: ldloc.1
IL_0069: ldloc.s 7
IL_006b: ldloc.3
IL_006c: call int32 Reader::Source(int32, int32)
IL_0071: ldloc.s 8
IL_0073: ldloc.s 7
IL_0075: sub
IL_0076: call valuetype [System.Runtime]System.Span`1<!!0> [System.Memory]System.MemoryExtensions::AsSpan<uint8>(!!0[], int32, int32)
IL_007b: stloc.s 10
IL_007d: ldloca.s 10
IL_007f: ldloc.2
IL_0080: ldloc.s 7
IL_0082: ldloc.s 8
IL_0084: call int32 Reader::Destination(int32, int32)
IL_0089: call valuetype [System.Runtime]System.Span`1<!!0> [System.Memory]System.MemoryExtensions::AsSpan<uint8>(!!0[], int32)
IL_008e: call instance void valuetype [System.Runtime]System.Span`1<uint8>::CopyTo(valuetype [System.Runtime]System.Span`1<!0>)
IL_0093: ldloc.s 4
IL_0095: ldloc.s 8
IL_0097: ldloc.s 7
IL_0099: sub
IL_009a: add
IL_009b: stloc.s 4
IL_009d: ldloc.3
IL_009e: ldloc.s 6
IL_00a0: add
IL_00a1: stloc.3
IL_00a2: br IL_0022
IL_00a7: ldloc.0
IL_00a8: callvirt instance uint8[] [System.Security.Cryptography]System.Security.Cryptography.IncrementalHash::GetHashAndReset()
IL_00ad: call string [System.Runtime]System.Convert::ToHexStringLower(uint8[])
IL_00b2: stloc.s 5
IL_00b4: ldloc.3
IL_00b5: ldloc.s 4
IL_00b7: ldloc.s 5
IL_00b9: ldarg.1
IL_00ba: call bool [System.Runtime]System.String::op_Equality(string, string)
IL_00bf: call bool Reader::CanRelease(int32, int32, bool)
IL_00c4: brtrue.s IL_00c9
IL_00c6: ldnull
IL_00c7: br.s IL_00ca
IL_00c9: ldloc.2
IL_00ca: stloc.s 9
IL_00cc: leave.s IL_00d8
} // end .try
finally
{
IL_00ce: ldloc.0
IL_00cf: brfalse.s IL_00d7
IL_00d1: ldloc.0
IL_00d2: callvirt instance void [System.Runtime]System.IDisposable::Dispose()
IL_00d7: endfinally
} // end handler
IL_00d8: ldloc.s 9
IL_00da: ret
} // end of method Reader::Read
