// SPDX-License-Identifier: MIT
pragma solidity ^0.8.9;

contract FileRegistry {
    struct File {
        bytes32 rootHash;
        uint256 chunkCount;
        address owner;
    }

    mapping(bytes32 => File) public files;

    event FileRegistered(bytes32 indexed fileHash, address indexed owner);

    function registerFile(bytes32 fileHash, bytes32 rootHash, uint256 chunkCount) external {
        require(files[fileHash].owner == address(0), "File already registered");
        files[fileHash] = File(rootHash, chunkCount, msg.sender);
        emit FileRegistered(fileHash, msg.sender);
    }

    function getFile(bytes32 fileHash) external view returns (bytes32 rootHash, uint256 chunkCount, address owner) {
        File memory f = files[fileHash];
        return (f.rootHash, f.chunkCount, f.owner);
    }
}